"""Read-side views shared by the app, its API and the MCP server."""
from __future__ import annotations

import json
import statistics
from datetime import date, timedelta

import numpy as np
import pandas as pd

from coach import goals as gl
from coach import profile as pf
from coach.config import Settings
from coach.db import DB
from coach.metrics import load as loadm
from coach.metrics import progress as prog
from coach.metrics.readiness import advice, readiness
from coach.metrics.zones import Athlete
from coach.sources.parsers import is_done
from coach.text import course_text
from coach.verdict import TYPE_FR, classify

QUALITY = {"seuil", "vma", "specifique", "longue_specifique", "course", "qualite_libre"}


def athlete(db: DB, s: Settings) -> Athlete:
    """Physiology used everywhere: the profile first, then .env, then COROS, then an estimate from the runs."""
    p = pf.load(db)
    est = json.loads(db.get_meta("hr_est") or "{}")
    hr_max = p.hr_max or s.hr_max or max(est.get("hr_max") or 0, pf.age_hr_max(p) or 0) or 190.0
    rhr = [d["rhr"] for d in db.daily((date.today() - timedelta(days=30)).isoformat()) if d.get("rhr")]
    hr_rest = p.hr_rest or s.hr_rest or (statistics.median(rhr) if rhr else 55.0)
    fit = [f for f in db.fitness() if f.get("threshold")]
    thr = p.threshold_pace or s.threshold_pace or (fit[-1]["threshold"] if fit else None) or est.get("threshold_pace") or 330.0
    return Athlete(hr_max=hr_max, hr_rest=round(hr_rest), lthr=p.lthr or s.lthr or est.get("lthr"), threshold_pace=thr,
                   sex=p.sex or s.sex, zone_method=p.zone_method, zone_edges=tuple(p.zone_edges), long_run_min=p.long_run_min)


def sources(db: DB, s: Settings) -> dict[str, str]:
    """Where each physiological value comes from, to show it next to the value."""
    p, est = pf.load(db), json.loads(db.get_meta("hr_est") or "{}")
    daily = any(d.get("rhr") for d in db.daily((date.today() - timedelta(days=30)).isoformat()))
    coros = any(f.get("threshold") for f in db.fitness())

    def src(key: str, *others: tuple[str, bool]) -> str:
        if getattr(p, key):
            return "saisie"
        if getattr(s, key):
            return "fichier .env"
        return next((name for name, ok in others if ok), "valeur par défaut")
    return {"hr_max": src("hr_max", ("estimée depuis tes séances", (est.get("hr_max") or 0) >= (pf.age_hr_max(p) or 0) and bool(est.get("hr_max"))),
                          ("estimée depuis ton âge", bool(p.birth_year))),
            "hr_rest": src("hr_rest", ("médiane sur 30 jours", daily)),
            "lthr": src("lthr", ("meilleures 20 minutes", bool(est.get("lthr"))), ("89 % de la FC max", True)),
            "threshold_pace": src("threshold_pace", ("COROS", coros), ("estimée depuis tes séances", bool(est.get("threshold_pace"))))}


def plan_meta(db: DB) -> dict | None:
    p = db.get_meta("plan")
    if not p:
        return None
    plan = json.loads(p)
    plan["phases"] = json.loads(db.get_meta("phases") or "[]")
    return plan


def _session_row(act: dict, an: dict | None, coach: dict | None) -> dict:
    m = (an or {}).get("metrics") or {}
    v = (an or {}).get("verdict") or {}
    return {
        "label_id": act["label_id"], "date": act["date"], "name": act.get("name"), "type": act.get("type"),
        "sport_type": act.get("sport_type"), "calories": act.get("calories"),
        "distance_km": act.get("distance_km"), "duration_s": act.get("duration_s"), "avg_pace": act.get("avg_pace"),
        "avg_hr": act.get("avg_hr"), "has_fit": bool(act.get("fit_path")),
        "kind": v.get("type"), "kind_fr": v.get("type_fr"), "score": v.get("score"), "headline": v.get("headline"),
        "structure": v.get("structure"), "planned": bool(v.get("planned")),
        "findings": v.get("findings", []), "flags": v.get("flags", []),
        "load": m.get("load"), "ef": m.get("ef"), "decoupling": (m.get("decoupling") or {}).get("decoupling_pct"),
        "easy_share": sum((m.get("zones_hr") or {}).get(k, 0) for k in ("Z1 récup", "Z2 endurance")) if m.get("zones_hr") else None,
        "coach_verdict": coach,
    }


def sessions(db: DB, days: int = 60, sports: str = "run") -> list[dict]:
    since = (date.today() - timedelta(days=days)).isoformat()
    an, written = db.analyses(), db.verdicts()
    return [_session_row(a, an.get(a["label_id"]), written.get(a["label_id"])) for a in db.activities(since, sports=sports)]


def sessions_between(db: DB, since: str, until: str, sports: str = "run") -> list[dict]:
    an, written = db.analyses(), db.verdicts()
    return [_session_row(a, an.get(a["label_id"]), written.get(a["label_id"])) for a in db.activities(since, until, sports)]


def session_detail(db: DB, label_id: str, with_records: bool = False) -> dict | None:
    act = db.activity(label_id)
    if not act:
        return None
    an = db.analysis(label_id)
    out = {"activity": act, "metrics": (an or {}).get("metrics"), "verdict": (an or {}).get("verdict"),
           "coach_verdict": db.verdict(label_id)}
    from coach import plans
    day = next((d for d in db.plan_days(act["date"], act["date"])), None)
    days = plans.Days(db)
    if day and not days(act["date"]):
        out["plan_off"] = plans.why_not(days.plan(act["date"]), act["date"])
    elif day:
        out["planned"] = [{"name": c["name"], "summary": course_text(c.get("json")), "status": c["status"]} for c in day["courses"]]
    if with_records and act.get("fit_path"):
        from coach.fit import read_fit
        fit = read_fit(act["fit_path"])
        out["records"], out["laps"] = fit.records, fit.laps
    return out


def summary_load(act: dict, a: Athlete) -> float:
    """Load of an activity known only by its summary (other sports, or a run without FIT file): 100 per hour at
    threshold heart rate, scaled by the square of the heart-rate reserve fraction (the hrTSS idea); 30 per hour
    without heart rate."""
    hours = (act.get("duration_s") or 0) / 3600
    if act.get("avg_hr") and a.lt_hr > a.hr_rest:
        f = min(1.1, max(0.3, (act["avg_hr"] - a.hr_rest) / (a.lt_hr - a.hr_rest)))
        return hours * 100 * f * f
    return hours * 30


def load_model(db: DB, s: Settings) -> dict:
    an = db.analyses()
    acts = db.activities()
    a = athlete(db, s)
    items = [(x["date"], an[x["label_id"]]["metrics"].get("load") or 0) if x["label_id"] in an else (x["date"], summary_load(x, a))
             for x in acts]
    items += [(x["date"], summary_load(x, a)) for x in db.activities(sports="other")]
    series = loadm.daily_load(items, end=date.today().isoformat())
    model = loadm.fitness_model(series)
    rows = [{"date": x["date"], "distance_m": m.get("distance_m") or 0, "moving_s": m.get("moving_s") or 0,
             "load": m.get("load") or 0, "zones_hr": m.get("zones_hr")}
            for x in acts if x["label_id"] in an for m in [an[x["label_id"]]["metrics"]]]
    # runs without a FIT file yet still count in the week's volume and load
    rows += [{"date": x["date"], "distance_m": (x.get("distance_km") or 0) * 1000, "moving_s": x.get("duration_s") or 0,
              "load": summary_load(x, a), "zones_hr": None} for x in acts if x["label_id"] not in an]
    weekly = loadm.weekly_summary(rows)
    last = model.iloc[-1].to_dict() if len(model) else {}
    return {"model": model, "weekly": weekly, "now": last, **loadm.monotony_strain(series)}


def progress(db: DB, s: Settings) -> dict:
    a = athlete(db, s)
    an = db.analyses()
    acts = [x for x in db.activities() if x["label_id"] in an]
    today = date.today()
    ref_hr = round(0.78 * a.hr_max)

    ef_rows = []
    for x in acts:
        m, v = an[x["label_id"]]["metrics"], an[x["label_id"]]["verdict"]
        if v.get("type") in ("footing", "longue") and m.get("ngp_pace") and m.get("avg_hr"):
            ef_rows.append({"date": x["date"], "avg_hr": m["avg_hr"], "ngp_speed": 1000 / m["ngp_pace"], "ef": m.get("ef")})
    pace_hr = prog.speed_at_hr(ef_rows, ref_hr)

    def best(window_days: int, before: date | None = None):
        end = before or today
        start = (end - timedelta(days=window_days)).isoformat()
        eff, dur = {}, {}
        for x in acts:
            if not (start <= x["date"] <= end.isoformat()):
                continue
            m = an[x["label_id"]]["metrics"]
            for k, t in (m.get("best_efforts") or {}).items():
                if k not in eff or t < eff[k][0]:
                    eff[k] = (t, x["date"])
            for k, v in (m.get("best_durations") or {}).items():
                if int(k) not in dur or v > dur[int(k)]:
                    dur[int(k)] = v
        return eff, dur

    eff90, _ = best(90)
    goal = gl.race(db, s)
    # Predictions are for the race being prepared (climb converted to flat km), else the profile's reference distance.
    D = goal.flat_distance_m if goal else pf.load(db).ref_distance_m

    # What was really run decides: repetitions and long continuous efforts, session by session.
    proofs = [{"date": date.fromisoformat(x["date"]), "label_id": x["label_id"], "records": m.get("records") or {},
               "reps": m.get("quality_segments") or []}
              for x in acts if x.get("sport_type") != 102 for m in [an[x["label_id"]]["metrics"]]]
    hr_fits = [(date.fromisoformat(x["date"]), an[x["label_id"]]["metrics"].get("hr_speed")) for x in acts]
    fit = [f for f in db.fitness() if f.get("vo2max") or f.get("p10")]
    last_fit = fit[-1] if fit else {}
    seuil = (1000 / a.threshold_pace) / prog.THRESHOLD_VMA_FRACTION if a.threshold_pace else None
    test = latest_vma_test(db, today, functional=True)

    def coros_vma(end: date) -> float | None:
        """The VMA COROS gives (its VO2max over 3.5, the usual conversion), as of a date."""
        rows = [f for f in fit if f.get("vo2max") and f["date"][:10] <= end.isoformat()]
        return (rows[-1]["vo2max"] / 3.5) / 3.6 if rows else None

    def retained(end: date) -> tuple[float | None, str, dict]:
        """Training VMA at a date, the one every pace is computed from: the value the athlete typed in (never expires),
        else a recent field test (6 minutes or timed effort), else the VMA COROS gives. Repetitions say little about
        capacity (they are rarely run flat out), so without COROS they only come after: the speeds really held in the
        best sessions, then the heart rate / speed line, then threshold pace."""
        typed = latest_vma_test(db, end, kinds=("manuel",))
        t = latest_vma_test(db, end, functional=True)
        paces = prog.estimate_vma(proofs, a.threshold_pace, end)
        cardio = prog.vma_from_hr_fits(hr_fits, a.hr_max, end)
        detail = {"paces": paces, "cardio": cardio}
        if typed:
            return typed["vma"], "saisie", detail
        if t:
            return t["vma"], "test", detail
        if c := coros_vma(end):
            return c, "coros", detail
        if paces:
            return paces["vma"], "allures", detail
        if cardio:
            return cardio["vma"], "cardio", detail
        return seuil, "seuil", detail

    v_ret, source, det = retained(today)
    paces_now, cardio_now = det["paces"], det["cardio"]
    vma = {
        "retenue": v_ret, "source": source, "test": test, "peak": latest_vma_test(db, today, kinds=("manuel",)),
        "allures": paces_now["vma"] if paces_now else None,
        "preuves": paces_now["sessions"][:6] if paces_now else [],
        "cardio": cardio_now["vma"] if cardio_now else None,
        "cardio_range": (cardio_now["vma_at_95"], cardio_now["vma_at_max"]) if cardio_now else None,
        "cardio_date": cardio_now["date"] if cardio_now else None,
        "seuil": seuil,
        "vo2max": (last_fit["vo2max"] / 3.5) / 3.6 if last_fit.get("vo2max") else None,  # Léger: VO2max ≈ 3.5 × VMA (km/h)
    }
    km_week = weekly_km(db)
    preds = race_times(v_ret, seuil if source != "seuil" else None, last_fit, D, km_week)
    estimate = float(np.median(list(preds.values()))) if preds else None

    series = []
    for w in range(8, -1, -1):
        end = today - timedelta(weeks=w)
        v, _, _ = retained(end)
        if v and v != seuil:
            series.append((end, from_vma(v, D, km_week)))
    if series and series[-1][1] and estimate:  # same shape, ending on the estimate shown next to it
        k = estimate / series[-1][1]
        series = [(d, t * k) for d, t in series]
    goal_day = goal.day if goal else None
    # the methods disagree, and the day itself counts (weather, course, shape of the day): about 1 %
    spread = ((max(preds.values()) - min(preds.values())) / 2 if len(preds) > 1 else 0.0) + 0.01 * (estimate or 0)
    proj = prog.projection_from_current(estimate, series, goal_day, today, spread=spread) if goal_day and estimate else None
    chance = prog.prob_under(goal.target_s, proj) if proj and goal.target_s else None
    # Pace of the reps, session by session, grouped by what kind of session it was: progress on the work
    # actually done, rather than heart-rate based indirect indicators.
    rep_trend = []
    for x in acts:
        if (today - date.fromisoformat(x["date"])).days > 120:
            continue
        v = an[x["label_id"]]["verdict"]
        work = [g for g in an[x["label_id"]]["metrics"].get("quality_segments") or []
                if g.get("avg_pace") and g["duration_s"] >= 40 and g["avg_pace"] < a.threshold_pace * 1.14]
        if work and v.get("type_fr") not in (None, "Footing", "Sortie longue", "Récupération", "Footing + accélérations"):
            rep_trend.append({"date": x["date"], "category": v["type_fr"], "structure": v.get("structure"),
                              "pace": float(np.median([g["avg_pace"] for g in work])),
                              "best": float(min(g["avg_pace"] for g in work)), "n": len(work)})

    return {"goal": goal, "distance_m": goal.distance_m if goal else D, "flat_distance_m": D,
            "athlete": a.__dict__ | {"lt_hr": a.lt_hr}, "ref_hr": ref_hr, "pace_at_hr": pace_hr, "ef_rows": ef_rows,
            "rep_trend": sorted(rep_trend, key=lambda r: r["date"]),
            "best_efforts": eff90, "vma": vma, "estimate": estimate, "predictions": preds, "endurance": km_week,
            "correction": from_vma(v_ret, D, km_week) / prog.predict_from_vma(v_ret, D) - 1 if v_ret else 0.0,
            "prediction_series": series, "projection": proj, "chance": chance}


VMA_SOURCES = {"saisie": "la VMA que tu as saisie", "coros": "COROS", "test": "ton test", "allures": "tes meilleures séances", "cardio": "cardio", "seuil": "allure seuil"}
TEST_VALID_DAYS = 70


def vma_tests(db: DB) -> list[dict]:
    return json.loads(db.get_meta("vma_tests") or "[]")


def latest_vma_test(db: DB, end: date, functional: bool = False, kinds: tuple[str, ...] | None = None) -> dict | None:
    """Most recent field test done before `end` and less than 10 weeks old (`functional`: 6 minutes or timed
    effort only; a typed-in ramp-test value is kept apart). Typed-in values don't expire."""
    kinds = ("6min", "effort") if functional else kinds
    ok = [t for t in vma_tests(db) if (kinds is None or t["kind"] in kinds)
          and 0 <= (end - date.fromisoformat(t["date"])).days < (10 ** 5 if t["kind"] == "manuel" else TEST_VALID_DAYS)]
    return max(ok, key=lambda t: t["date"]) if ok else None


def add_vma_test(db: DB, day: str, kind: str, vma: float, detail: str) -> None:
    tests = [t for t in vma_tests(db) if t["date"] != day] + [{"date": day, "kind": kind, "vma": vma, "detail": detail}]
    db.set_meta("vma_tests", json.dumps(sorted(tests, key=lambda t: t["date"])))


def delete_vma_test(db: DB, day: str) -> None:
    db.set_meta("vma_tests", json.dumps([t for t in vma_tests(db) if t["date"] != day]))


def weekly_km(db: DB, weeks: int = 6) -> float:
    """Usual weekly volume: what the last weeks say of endurance."""
    since = (date.today() - timedelta(days=7 * weeks - 1)).isoformat()
    return sum(x["distance_km"] or 0 for x in db.activities(since)) / weeks


def from_vma(vma: float, distance_m: float, km_week: float) -> float:
    t = prog.predict_from_vma(vma, distance_m)
    return t * prog.endurance_correction(km_week, distance_m, t)


def race_times(vma: float | None, threshold_vma: float | None, fit: dict, distance_m: float, km_week: float) -> dict[str, float]:
    """Time over a distance, method by method. COROS and threshold pace always stay in: turning a VMA into a race time
    assumes an endurance that isn't measured, so no single VMA should decide alone. The estimate is the median."""
    m = {}
    if vma:
        m["VMA d'entraînement"] = from_vma(vma, distance_m, km_week)
    if threshold_vma:
        m["Allure seuil"] = from_vma(threshold_vma, distance_m, km_week)
    if t := coros_prediction(fit, distance_m):
        m["COROS"] = t
    return m


def estimate_over(db: DB, s: Settings, distance_m: float, ascent_m: float = 0, day: str | None = None) -> dict:
    """What the athlete could run today over a distance, and on race day when it is known, to say it while a goal is
    being written."""
    pr = progress(db, s)
    vma, fit = pr["vma"], next((f for f in reversed(db.fitness()) if f.get("p10")), {})
    D = distance_m + 10 * (ascent_m or 0)
    m = race_times(vma.get("retenue"), vma.get("seuil") if vma["source"] != "seuil" else None, fit, D, weekly_km(db))
    if not m:
        return {"estimate": None, "projection": None}
    now, lo, hi = float(np.median(list(m.values()))), min(m.values()), max(m.values())
    proj = None
    if day and date.fromisoformat(day) > date.today():
        proj = prog.projection_from_current(now, pr["prediction_series"], date.fromisoformat(day), date.today(), spread=(hi - lo) / 2 + 0.01 * now)
    return {"estimate": now, "low": lo, "high": hi, "projection": proj}


def coros_prediction(fit: dict, distance_m: float) -> float | None:
    """COROS predicts four distances; another one is extended from the closest with Riegel's formula."""
    known = [(d, fit[k]) for d, k in RACE_DISTANCES.values() if fit.get(k)]
    if not known:
        return None
    d, t = min(known, key=lambda x: abs(np.log(x[0] / distance_m)))
    return t if abs(d - distance_m) < 150 else prog.riegel(t, d, distance_m)


RACE_DISTANCES = {"5 km": (5000, "p5"), "10 km": (10000, "p10"), "Semi-marathon": (21097, "half"), "Marathon": (42195, "marathon")}


def predictions_all(db: DB, s: Settings, pr: dict | None = None) -> list[dict]:
    """5 km to marathon: from the retained VMA, from COROS threshold pace, COROS's own predictions, the median of
    those, and the best real run at that distance for reference."""
    from coach import history as hist
    pr = pr or progress(db, s)
    vma = pr["vma"]
    fit = next((f for f in reversed(db.fitness()) if f.get("p10")), {})
    recs, km_week = hist.best_times(db), pr["endurance"]
    out = []
    distances = {name: d for name, (d, _) in RACE_DISTANCES.items()}
    D = pr["flat_distance_m"]
    if not any(abs(D - d) < 150 for d in distances.values()):  # an unusual race distance gets its own row
        distances[gl.distance_label(D) + (" (équivalent plat)" if pr["goal"] and pr["goal"].ascent_m else "")] = D
    for name, dist in sorted(distances.items(), key=lambda x: x[1]):
        m = race_times(vma.get("retenue"), vma.get("seuil") if vma["source"] != "seuil" else None, fit, dist, km_week)
        est = float(np.median(list(m.values()))) if m else None
        r = recs.get(dist)
        out.append({"distance": name, "meters": dist, "methods": m, "estimate": est,
                    "pace": est / (dist / 1000) if est else None,
                    "real": {"time": r["time"], "date": r["date"], "approx": r["approx"], "label_id": r["label_id"], "pace": r["time"] / (dist / 1000)} if r else None})
    return out


def goal_track(db: DB, s: Settings, pr: dict | None = None) -> list[dict]:
    """Week-by-week record of the estimate, the race-day projection and the chances of the time aimed at. The
    current week is (re)written on each call, so the history builds up week after week (earlier weeks aren't
    reconstructed: the estimate combines methods whose past values aren't all known)."""
    pr = pr or progress(db, s)
    goal, proj = pr["goal"], pr["projection"]
    if not goal:
        return []
    stored = json.loads(db.get_meta("goal_track") or "[]")
    # rows written before goals had an id belong to the goal set in .env
    mine = lambda t: t.get("goal", "env") == goal.id  # noqa: E731
    track = {t["week"]: t for t in stored if mine(t)}
    if proj and pr["estimate"]:
        today = date.today()
        wk = (today - timedelta(days=today.weekday())).isoformat()
        track[wk] = {"week": wk, "goal": goal.id, "estimate": pr["estimate"], "projected": proj["projected"], "low": proj["low"],
                     "high": proj["high"], "chance": pr["chance"], "source": "mesuré"}
    rows = sorted(track.values(), key=lambda t: t["week"])
    db.set_meta("goal_track", json.dumps([t for t in stored if not mine(t)] + rows))
    return rows


def plan_view(db: DB, s: Settings, back: int = 14, ahead: int = 14) -> list[dict]:
    a = athlete(db, s)
    today = date.today()
    days = db.plan_days((today - timedelta(days=back)).isoformat(), (today + timedelta(days=ahead)).isoformat())
    from coach import plans
    counts = plans.Days(db)
    acts_by_day: dict[str, list] = {}
    an = db.analyses()
    for x in db.activities((today - timedelta(days=back)).isoformat()):
        acts_by_day.setdefault(x["date"], []).append(_session_row(x, an.get(x["label_id"]), None))
    out = []
    for d in days:
        course = next((c["json"] for c in d["courses"] if c.get("json")), None)
        done_acts = acts_by_day.get(d["date"], [])
        if d["rest"] or not d["courses"]:
            status = "repos"
        elif done_acts or any(is_done(c["status"]) for c in d["courses"]):
            status = "faite"
        elif not counts(d["date"]):
            status = "non suivi"
        elif d["date"] < today.isoformat():
            status = "manquée"
        else:
            status = "à venir"
        kind = classify(course, {}, a) if course else None
        out.append({"date": d["date"], "day_no": d["day_no"], "status": status, "kind": kind,
                    "kind_fr": TYPE_FR.get(kind) if kind else None,
                    "courses": [{"name": c["name"], "summary": course_text(c.get("json"))} for c in d["courses"]],
                    "done": done_acts})
    return out


def readiness_today(db: DB, s: Settings) -> dict:
    daily = db.daily((date.today() - timedelta(days=35)).isoformat())
    lm = load_model(db, s)
    tsb = lm["now"].get("tsb") if lm["now"] else None
    r = readiness(daily, None if tsb is None or pd.isna(tsb) else float(tsb))
    today = next((p for p in plan_view(db, s, back=0, ahead=0) if p["date"] == date.today().isoformat()), None)
    kind = today["kind"] if today and today["status"] == "à venir" else None
    r["today"] = today
    r["advice"] = advice(r["level"], kind) if r["score"] is not None else None
    return r


def goal_summary(db: DB, s: Settings, pr: dict | None = None) -> dict | None:
    g = gl.current(db, s)
    if not g:
        return None
    vma = (pr or progress(db, s))["vma"].get("retenue") if g.kind == "vma" else None
    return {**g.__dict__, "type": gl.KINDS[g.kind], "avancement": gl.progress(db, g, vma)}


def overview(db: DB, s: Settings) -> dict:
    """Compact summary for Claude (MCP) and the API."""
    lm = load_model(db, s)
    now = {k: (None if v is None or pd.isna(v) else round(float(v), 2)) for k, v in lm["now"].items()}
    pr = progress(db, s)
    return {
        "date": date.today().isoformat(),
        "athlete": pf.load(db).name or None,
        "objectif": goal_summary(db, s, pr),
        "autres_objectifs": [g.__dict__ for g in gl.all_goals(db, s) if not g.archived],
        "forme_du_jour": readiness_today(db, s),
        "charge": {**now, "monotony": lm["monotony"], "strain": lm["strain"]},
        "predictions_s": {k: round(v) for k, v in pr["predictions"].items()},
        "distance_reference_m": pr["distance_m"],
        "estimation_s": round(pr["estimate"]) if pr["estimate"] else None,
        "projection": pr["projection"],
        "chance_temps_vise": pr["chance"],
        "vma_m_s": pr["vma"],
        "predictions_distances": [{"distance": r["distance"], "estimation_s": round(r["estimate"]) if r["estimate"] else None,
                                   "methodes_s": {k: round(v) for k, v in r["methods"].items()}, "meilleure_reelle": r["real"]}
                                  for r in predictions_all(db, s, pr)],
        "dernieres_seances": [{k: r[k] for k in ("label_id", "date", "name", "kind_fr", "score", "findings", "distance_km")}
                              for r in sessions(db, 14)],
        "a_venir": [p for p in plan_view(db, s, back=0, ahead=10) if p["status"] == "à venir"],
    }
