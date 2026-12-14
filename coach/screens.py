"""One function per screen of the app: everything a screen shows, in one JSON-ready dict. The calculations stay in
service, metrics, history…; here they are only gathered and shaped."""
from __future__ import annotations

import json
import statistics
from datetime import date, timedelta

import numpy as np
import pandas as pd

from coach import alerts as al
from coach import free, plans
from coach import athletes, plan_edit, report, service
from coach import goals as gl
from coach import history as hist
from coach import plan_builder as pb
from coach import profile as pf
from coach.config import Settings
from coach.db import DB
from coach.metrics import progress as prog
from coach.metrics import sleep as sl
from coach.metrics.intervals import flatten_course
from coach.sources import coros
from coach.text import course_text, section_text
from coach.verdict import TYPE_FR, classify, main_work

RUN = (100, 101, 102, 103, None)
HARD = ("VMA", "Seuil", "Allure", "Tempo", "Fartlek", "Côtes", "Course", "Sortie longue avec")


def _monday(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _num(v) -> float | None:
    return None if v is None or v != v else float(v)


def _mean(xs) -> float | None:
    xs = [x for x in xs if x is not None and x == x]
    return statistics.fmean(xs) if xs else None


def state(db: DB, s: Settings) -> dict:
    """What the frame of the app needs: who, what is connected, what waits."""
    p = pf.load(db)
    plan = service.plan_meta(db)
    has = bool(db.activities(sports="all"))
    return {"athlete": {"slug": s.athlete, "name": p.name}, "athletes": athletes.listing(), "has_data": has,
            "last_sync": db.get_meta("last_sync"), "coros": coros.connected(s), "pending": len(pending(db)),
            "plan": {"name": plan.get("name"), "local": plan_edit.is_local(plan)} if plan else None}


# ---- today ------------------------------------------------------------------------------------------------

def _course_label(course: dict, a) -> str:
    if course.get("sportType") == 4:
        return "Repos"
    if (course.get("courseName") or "").startswith("COURSE"):
        return "Course"
    if "marche" in (course.get("courseName") or ""):
        return "Reprise"
    k = classify(course, {}, a)
    # 30/30 look like strides and a long-race pace like threshold: the name says what the session is for
    for start, label in (("VMA", "vma"), ("Côtes", "vma"), ("Allure", "specifique"), ("Sortie longue", "longue")):
        if (course.get("courseName") or "").startswith(start) and not (label == "longue" and k == "longue_specifique"):
            k = label
    return TYPE_FR.get(k, k)


def _steps(course: dict, thr: float) -> list[dict]:
    """The session as a drawing: each step with its seconds and its effort, from 0 (standing) to 1 (faster than VMA)."""
    out = []
    for st in flatten_course(course):
        pace = (st.pace_lo + st.pace_hi) / 2 if st.pace_lo and st.pace_hi else None
        v = st.target_value or 0
        sec = v if st.target_type == 2 else v / 1000 * (pace or thr * 1.5) if st.target_type == 1 else 60
        effort = min(1.0, max(0.2, 0.3 + 0.55 * (thr * 1.35 - pace) / (thr * 0.35))) if pace else 0.15
        out.append({"k": st.kind, "s": round(sec), "e": round(effort, 2)})
    return out


def vma_now(db: DB, s: Settings) -> float | None:
    """Training VMA (m/s), the one every pace is written from."""
    return service.progress(db, s)["vma"].get("retenue")


def intensity(course: dict, vma: float | None) -> tuple[float, float] | None:
    """The hardest work of a session in % of VMA (low, high): strides aside, which are short and run by feel."""
    if not vma:
        return None
    work = [st for st in flatten_course(course) if st.kind == "work" and st.pace_lo and st.pace_hi
            and not (st.target_type == 1 and (st.target_value or 0) < 200)]
    if not work:
        return None
    st = min(work, key=lambda x: x.pace_lo + x.pace_hi)
    return round(1000 / st.pace_hi / vma * 100), round(1000 / st.pace_lo / vma * 100)


def _courses(cs: list[dict], a, vma: float | None = None) -> list[dict]:
    out = []
    for c in cs:
        if c.get("sportType") == 4:
            continue
        steps = _steps(c, a.threshold_pace)
        out.append({"name": c["courseName"], "text": course_text(c), "description": c.get("courseDescription"), "vma_pct": intensity(c, vma),
                    "km": plan_edit.course_km(c), "kind": _course_label(c, a), "steps": steps, "minutes": round(sum(x["s"] for x in steps) / 60),
                    "lines": [section_text(x) for x in c.get("sections") or []], "race": c["courseName"].startswith("COURSE")})
    return out


def _done(row: dict) -> dict:
    keys = ("label_id", "date", "name", "type", "sport_type", "distance_km", "duration_s", "avg_pace", "avg_hr", "kind_fr",
            "structure", "headline", "score", "planned", "load")
    return {k: row.get(k) for k in keys} | {"finding": (row.get("findings") or [None])[0], "run": row.get("sport_type") in RUN}


def free_rows(xs: list[dict], a, vma: float | None) -> list[dict]:
    """Sessions put on the calendar outside the plan."""
    return [{**_courses([x["course"]], a, vma)[0], "id": x["id"], "date": x["date"], "sent": x.get("sent") or []} for x in xs]


def week(db: DB, s: Settings, monday: date, waiting: dict | None = None, vma: float | None = None) -> dict:
    """Seven days, planned and done side by side (every sport; only runs count in the kilometres)."""
    a = service.athlete(db, s)
    today = date.today().isoformat()
    waiting = pending(db) if waiting is None else waiting
    end = monday + timedelta(days=6)
    plan_days = {d["date"]: d for d in db.plan_days(monday.isoformat(), end.isoformat())}
    extra = free.on(db, monday.isoformat(), end.isoformat())
    counts = plans.Days(db)
    by_day: dict[str, list] = {}
    for x in service.sessions_between(db, monday.isoformat(), end.isoformat(), sports="all"):
        by_day.setdefault(x["date"], []).append(_done(x))
    days = []
    for i in range(7):
        d = (monday + timedelta(days=i)).isoformat()
        row = plan_days.get(d)
        cs = effective(row, waiting) if row else []
        runs = [x for x in by_day.get(d, []) if x["run"]]
        done = bool(runs) or (row is not None and plan_edit.day_is_done(row))
        days.append({"date": d, "in_plan": row is not None, "planned": _courses(cs, a, vma), "done": by_day.get(d, []), "free": free_rows(extra.get(d, []), a, vma),
                     "planned_km": sum(plan_edit.course_km(c) for c in cs), "done_km": sum(x["distance_km"] or 0 for x in runs),
                     "quality": any(plan_edit.is_quality_course(c, a.threshold_pace) for c in cs),
                     "status": "faite" if cs and done else "libre" if done else "repos" if not cs else
                               "non suivi" if not counts(d) else "manquée" if d < today else "à venir",
                     "counted": counts(d),
                     "pending": d in waiting, "editable": row is not None and d >= today and not done})
    return {"start": monday.isoformat(), "end": end.isoformat(), "days": days,
            "planned_km": sum(d["planned_km"] for d in days), "done_km": sum(d["done_km"] for d in days),
            "n_planned": sum(1 for d in days if d["planned"]), "n_done": sum(1 for d in days if d["status"] == "faite"), "n_runs": sum(1 for d in days for x in d["done"] if x["run"]),
            "n_quality": sum(1 for d in days if d["quality"]),
            "hours": sum((x["duration_s"] or 0) for d in days for x in d["done"]) / 3600,
            "load": sum((x["load"] or 0) for d in days for x in d["done"])}


def odds(proj: dict | None) -> list[list[float]]:
    """Chances of each time around the projection: the screen shows them while the athlete picks a time."""
    if not proj:
        return []
    p, step = proj["projected"], max(5, round(proj["projected"] * 0.004))
    return [[t, round(prog.prob_under(t, proj), 3)] for t in range(round(p * 0.8), round(p * 1.25), step)]


def estimate(db: DB, s: Settings, distance_m: float, ascent_m: float = 0, day: str | None = None) -> dict:
    r = service.estimate_over(db, s, distance_m, ascent_m, day)
    return {**r, "odds": odds(r["projection"])}


def goal_card(db: DB, s: Settings, pr: dict) -> dict | None:
    g = gl.current(db, s)
    if not g:
        return None
    out = {**g.__dict__, "kind_fr": gl.KINDS[g.kind], "is_race": g.is_race,
           "days_left": (g.day - date.today()).days if g.day else None}
    if g.is_race and pr["goal"] and pr["goal"].id == g.id:
        proj = pr["projection"]
        out |= {"estimate": pr["estimate"], "projection": proj, "chance": pr["chance"], "odds": odds(proj)}
    elif not g.is_race:
        out["progress"] = gl.progress(db, g, pr["vma"].get("retenue"))
    return out


def race_result(db: DB, s: Settings) -> dict | None:
    r = gl.recent_race(db, s)
    if not r:
        return None
    g, t = r["goal"], r["time_s"]
    return {"goal": g.__dict__, "time_s": t, "label_id": r["label_id"], "measured": r["measured"],
            "pace": t / (g.distance_m / 1000) if t else None,
            "target_s": g.target_s, "reached": t <= g.target_s if t and g.target_s else None}


def load_now(db: DB, s: Settings, lm: dict | None = None) -> dict:
    lm = lm or service.load_model(db, s)
    m, now = lm["model"], lm["now"]
    coros = next((d for d in reversed(db.daily((date.today() - timedelta(days=4)).isoformat())) if d.get("load_ratio")), None)
    ago = lambda k, n: _num(m[k].iloc[-1 - n]) if len(m) > n else None  # noqa: E731
    ctl, before = _num(now.get("ctl")), ago("ctl", 28) if len(m) else None
    return {"ctl": ctl, "atl": _num(now.get("atl")), "tsb": _num(now.get("tsb")),
            "ratio": coros["load_ratio"] if coros else _num(now.get("acwr")), "ratio_source": "COROS" if coros else "calculé",
            "ctl_change": ctl - before if ctl is not None and before is not None else None,
            # weekly rise of fitness: more than 5 to 7 points a week is hard to absorb
            "ramp": ctl - ago("ctl", 7) if ctl is not None and len(m) > 7 else None,
            "week": float(m["load"].tail(7).sum()) if len(m) else 0.0,
            "usual_week": float(m["load"].iloc[:-7].tail(28).sum() / 4) if len(m) >= 35 else None,
            "monotony": lm["monotony"], "strain": lm["strain"],
            "spark": {k: [_num(v) for v in m[k].tail(42)] for k in ("ctl", "atl", "tsb")} if len(m) else {}}


def today(db: DB, s: Settings) -> dict:
    a, d = service.athlete(db, s), date.today()
    pr = service.progress(db, s)
    service.goal_track(db, s, pr)  # keeps this week's point of the goal tracking
    r = service.readiness_today(db, s)
    plan_today = next(iter(db.plan_days(d.isoformat(), d.isoformat())), None)
    cs = effective(plan_today, pending(db)) if plan_today else []
    v = pr["vma"].get("retenue")
    nxt = next(({"date": x["date"], "courses": _courses(plan_edit.day_courses(x), a, v)}
                for x in db.plan_days((d + timedelta(days=1)).isoformat()) if plan_edit.day_courses(x)), None)
    later = [x for x in free.upcoming(db, 60) if x["date"] > d.isoformat()]
    if later and (not nxt or later[0]["date"] < nxt["date"]):
        nxt = {"date": later[0]["date"], "courses": free_rows([y for y in later if y["date"] == later[0]["date"]], a, v), "free": True}
    rep = report.ensure_last_week(db, s) if db.activities(sports="all") else None
    last = service.sessions(db, 45, sports="all")[:6]
    main = gl.current(db, s)
    return {"date": d.isoformat(), "goal": goal_card(db, s, pr), "race_result": race_result(db, s),
            "other_goals": [{**g.__dict__, "kind_fr": gl.KINDS[g.kind], "is_race": g.is_race,
                             "progress": gl.progress(db, g, pr["vma"].get("retenue"))}
                            for g in gl.all_goals(db, s) if not g.archived and (main is None or g.id != main.id) and (not g.is_race or g.day >= d)],
            "readiness": {k: r.get(k) for k in ("score", "level", "reasons", "advice", "date")},
            "today": {"in_plan": plan_today is not None, "courses": _courses(cs, a, v),
                      "free": free_rows(free.on(db, d.isoformat(), d.isoformat()).get(d.isoformat(), []), a, v),
                      "done": [_done(x) for x in service.sessions_between(db, d.isoformat(), d.isoformat(), sports="all")]},
            "next": nxt, "week": week(db, s, _monday(d), vma=v), "load": load_now(db, s), "alerts": al.alerts(db, s),
            "report": {k: rep[k] for k in ("week", "end", "summary", "proposals")} if rep else None,
            "vma": pr["vma"].get("retenue"), "estimate": pr["estimate"], "distance_m": pr["distance_m"],
            "recent": [_thumb(x, db) for x in last]}


# ---- activities --------------------------------------------------------------------------------------------

def _thumb(row: dict, db: DB, points: int = 60) -> dict:
    tr = ((db.analyses().get(row["label_id"]) or {}).get("metrics") or {}).get("track") or []
    step = max(1, len(tr) // points)
    return {**_done(row), "track": [[p[0], p[1]] for p in tr[::step]]}


def activities(db: DB, s: Settings, days: int = 91, sport: str = "run") -> dict:
    rows = service.sessions(db, days, sports=sport)
    return {"rows": [_thumb(x, db, 40) | {"category": x["kind_fr"] or x["type"] or "Autre"} for x in rows]}


def _streams(rec: pd.DataFrame, n: int = 700) -> dict | None:
    """Pace, heart rate, altitude and cadence along the distance, smoothed and thinned out for the screen."""
    if rec is None or not len(rec):
        return None
    r = rec
    sp = r["speed"].where(r["speed"] > 0.8).rolling(20, min_periods=5, center=True).mean()
    df = pd.DataFrame({"t": r["elapsed"], "km": r["distance"] / 1000, "speed": sp.where(sp > 0.6),
                       "hr": r["hr"].where(r["elapsed"] >= 60), "alt": r["altitude"].rolling(15, min_periods=1, center=True).mean(),
                       "cad": r["cadence"].rolling(20, min_periods=5, center=True).mean(), "lat": r["lat"], "lon": r["lon"],
                       "power": r["power"].rolling(20, min_periods=5, center=True).mean() if "power" in r else np.nan})
    df = df.iloc[:: max(1, len(df) // n)]
    out = {"km": df["km"].round(3).tolist(), "t": df["t"].round(0).tolist()}
    for k, dec in (("speed", 3), ("hr", 0), ("alt", 1), ("cad", 0), ("power", 0)):
        out[k] = df[k].round(dec).tolist() if df[k].notna().sum() > 10 else None
    out["latlon"] = [[round(a, 5), round(b, 5)] if a == a and b == b else None for a, b in zip(df["lat"], df["lon"])] \
        if df["lat"].notna().sum() > 10 else None
    return out


def activity(db: DB, s: Settings, label_id: str) -> dict | None:
    d = service.session_detail(db, label_id, with_records=True)
    if not d:
        return None
    a = service.athlete(db, s)
    act, m, v = d["activity"], d.get("metrics") or {}, d.get("verdict") or {}
    is_run = act.get("sport_type") in RUN
    ans = db.analyses()
    same, kind = [], v.get("type_fr")
    if kind and is_run:
        for x in service.sessions(db, 3650):
            if x["kind_fr"] != kind:
                continue
            mx = (ans.get(x["label_id"]) or {}).get("metrics") or {}
            reps = [g["avg_pace"] for g in main_work(mx, a)]
            same.append({"label_id": x["label_id"], "date": x["date"], "structure": x.get("structure") or "", "km": x["distance_km"],
                         "pace": x["avg_pace"] or mx.get("avg_pace"), "hr": x["avg_hr"] or mx.get("avg_hr"), "ef": x.get("ef"),
                         "reps": statistics.median(reps) if reps else None})
    before = [x for x in same if x["date"] < act["date"]][:12]
    segments = [{"from": g["start_idx"], "to": g["end_idx"]} for g in main_work(m, a)] if kind and kind.startswith(HARD) else []
    rec = d.get("records")
    if rec is not None and len(rec):
        km = (rec["distance"] / 1000).to_numpy()
        segments = [{"from": float(km[g["from"]]), "to": float(km[min(g["to"], len(km) - 1)])} for g in segments if g["from"] < len(km)]
    else:
        segments = []
    drop = ("track", "quality_segments", "records", "hr_speed")
    return {"activity": act, "run": is_run, "metrics": {k: x for k, x in m.items() if k not in drop} or None,
            "track": m.get("track") or [], "verdict": v or None, "coach_verdict": d["coach_verdict"], "planned": d.get("planned"),
            "streams": _streams(rec) if rec is not None else None, "segments": segments,
            "laps": [{"distance_m": x.get("distance_m"), "time_s": x.get("timer_s") or x.get("elapsed_s"), "avg_hr": x.get("avg_hr"),
                      "max_hr": x.get("max_hr")} for x in d.get("laps") or []],
            "usual": {"n": len(before), "pace": _mean([x["pace"] for x in before]), "hr": _mean([x["hr"] for x in before]),
                      "km": _mean([x["km"] for x in before]), "ef": _mean([x["ef"] for x in before])} if len(before) >= 3 else None,
            "same": sorted(same, key=lambda x: x["date"]), "threshold_pace": a.threshold_pace,
            "hr_zones": [{"name": n, "lo": lo, "hi": hi} for n, lo, hi in a.hr_zone_bounds()]}


# ---- shape: load, recovery, sleep ---------------------------------------------------------------------------

def form(db: DB, s: Settings, days: int = 90) -> dict:
    lm = service.load_model(db, s)
    m, w, d = lm["model"], lm["weekly"], date.today()
    p = pf.load(db)
    weeks = []
    if len(w):
        for ts, r in w.tail(max(8, round(days / 7))).iterrows():
            weeks.append({"week": ts.date().isoformat(), **{k: _num(r[k]) for k in ("km", "hours", "load", "pct_low", "pct_mid", "pct_high")},
                          "sessions": int(r["sessions"])})
    a, an = service.athlete(db, s), db.analyses()
    since = (d - timedelta(days=days)).isoformat()
    sports: dict[str, dict] = {}
    zones = dict.fromkeys(("Z1 récup", "Z2 endurance", "Z3 tempo", "Z4 seuil", "Z5 VO2max"), 0.0)
    for x in db.activities(since, sports="all"):
        mx = (an.get(x["label_id"]) or {}).get("metrics") or {}
        run = x["sport_type"] in RUN
        sp = sports.setdefault("Course à pied" if run else x["type"] or "Autre", {"n": 0, "hours": 0.0, "load": 0.0, "km": 0.0})
        sp["n"] += 1
        sp["hours"] += (x.get("duration_s") or mx.get("moving_s") or 0) / 3600
        sp["km"] += x.get("distance_km") or (mx.get("distance_m") or 0) / 1000
        sp["load"] += (mx.get("load") or 0) if run and mx else service.summary_load(x, a)
        for k, f in (mx.get("zones_hr") or {}).items() if run else ():
            zones[k] += f * (mx.get("moving_s") or 0) / 3600
    tail = m.tail(days)
    return {"now": load_now(db, s, lm), "easy_target": p.easy_target,
            "days": [{"date": ts.date().isoformat(), **{k: _num(r[k]) for k in ("load", "ctl", "atl", "tsb", "acwr")}} for ts, r in tail.iterrows()],
            "weeks": weeks, "sports": [{"sport": k, **v} for k, v in sorted(sports.items(), key=lambda kv: -kv[1]["load"])],
            "zones": [{"name": n, "hours": zones[n], "lo": lo, "hi": hi} for n, lo, hi in a.hr_zone_bounds()]}


def recovery(db: DB, s: Settings, days: int = 60) -> dict:
    r = service.readiness_today(db, s)
    daily = db.daily((date.today() - timedelta(days=days + 7)).isoformat())
    df = pd.DataFrame(daily)
    rows = []
    if len(df):
        df["hrv_7"] = pd.to_numeric(df["hrv"], errors="coerce").rolling(7, min_periods=3).mean()
        df["rhr_7"] = pd.to_numeric(df["rhr"], errors="coerce").rolling(7, min_periods=3).mean()
        rows = df.tail(days)[["date", "hrv", "hrv_lo", "hrv_hi", "hrv_7", "rhr", "rhr_7", "sleep_score"]].to_dict("records")
    last = lambda k: next((x[k] for x in reversed(daily) if x.get(k) is not None), None)  # noqa: E731
    base = lambda k: _mean([x.get(k) for x in daily[-35:-7]])  # noqa: E731
    return {"readiness": {k: r.get(k) for k in ("score", "level", "reasons", "advice")}, "days": rows,
            "hrv": {"last": last("hrv"), "base": base("hrv"), "lo": last("hrv_lo"), "hi": last("hrv_hi")},
            "rhr": {"last": last("rhr"), "base": base("rhr")},
            "recovery_pct": next((f["recovery_pct"] for f in reversed(db.fitness()) if f.get("recovery_pct")), None)}


def sleep(db: DB, s: Settings, days: int = 90) -> dict:
    target = pf.load(db).sleep_target_min
    df = sl.frame(db.sleep())
    if df.empty:
        return {"nights": [], "target": target}
    d = date.today()
    hard = any((x.get("kind_fr") or "").startswith(HARD) for x in service.sessions_between(db, d.isoformat(), d.isoformat()))
    rec = sl.recommended(df, hard, load_now(db, s)["ratio"], d, target)
    win = df[df["date"].dt.date >= d - timedelta(days=days)].copy()
    cols = ["total_min", "main_min", "naps_min", "score", "deep_pct", "light_pct", "rem_pct", "awake_pct", "awake_min", "awake_count",
            "bed_h", "wake_h"]
    nights = [{"date": r["date"].date().isoformat(), **{k: _num(r[k]) for k in cols}, "naps": r["naps"]} for _, r in win.iterrows()]
    wd, mo, yr = sl.by_period(win, "weekday"), sl.by_period(df, "month"), sl.by_period(df, "year")
    clock = lambda h, e=False: sl.hhmm(h, evening=e)  # noqa: E731
    reg = sl.regularity(win)
    return {"target": target, "nights": nights, "tonight": {"minutes": rec["minutes"], "reasons": rec["reasons"], "debt_min": rec["debt_min"],
                                                            "wake": clock(rec["wake"]), "bedtime": clock(rec["bedtime"])},
            "average": _num(win["total_min"].mean()) if len(win) else None, "score": _num(win["score"].mean()) if len(win) else None,
            "regularity": {**reg, "bed": clock(reg["bed_mean"], True), "wake": clock(reg["wake_mean"])},
            "phases": [{"key": k, "name": n, "ref": sl.PHASE_REF[k], "value": _num(win[k].mean())} for k, n in sl.PHASE_FR.items()],
            "weekdays": [{"day": int(r["key"]), "total": _num(r["total"]), "nights": int(r["nights"])} for _, r in wd.iterrows()],
            "months": [{"month": r["key"].date().isoformat(), "main": _num(r["main"]), "naps": _num(r["naps"])} for _, r in mo.iterrows()],
            "years": [{"year": int(r["key"]), "total": _num(r["total"]), "score": _num(r["score"]), "nights": int(r["nights"])} for _, r in yr.iterrows()]}


# ---- progress -----------------------------------------------------------------------------------------------

CURVE = [(400, "400 m"), (1000, "1 km"), (1609, "1 mile"), (3000, "3 km"), (5000, "5 km"), (10000, "10 km"), (15000, "15 km"),
         (21097, "Semi"), (30000, "30 km"), (42195, "Marathon")]


def training_paces(a, vma: float, goal: gl.Goal | None, estimate: float | None, distance_m: float) -> list[dict]:
    vp, (easy_fast, easy_slow) = 1000 / vma, pb.easy_pace(vma)
    rows = [("Endurance", easy_fast, easy_slow, "64-72 % VMA, tu peux parler"),
            ("Seuil", a.threshold_pace - 5, a.threshold_pace + 5, "tenable environ 1 h"),
            ("VMA longue", vp / 1.00, vp / 0.96, "800 à 1200 m, 3 à 4 min"),
            ("VMA courte", vp / 1.07, vp / 1.03, "200 à 400 m, 30/30")]
    if estimate:
        rows.insert(2, (f"Allure {gl.distance_label(distance_m)}", estimate / (distance_m / 1000), None, "ton niveau du moment"))
    if goal and goal.pace:
        rows.insert(3, ("Allure visée", goal.pace, None, goal.label))
    return [{"name": n, "fast": f, "slow": sl_, "hint": h} for n, f, sl_, h in rows]


def progress(db: DB, s: Settings) -> dict:
    a, d = service.athlete(db, s), date.today()
    pr = service.progress(db, s)
    an, vma = db.analyses(), pr["vma"]
    eff, cadence, durability = [], [], []
    for x in reversed(db.activities((d - timedelta(days=365)).isoformat())):
        e = an.get(x["label_id"])
        if not e:
            continue
        m, kind = e["metrics"], e["verdict"].get("type_fr") or ""
        if m.get("cadence") and m.get("avg_pace") and x.get("sport_type") != 102:
            cadence.append({"date": x["date"], "cadence": m["cadence"], "stride": m.get("stride_m"), "pace": m["avg_pace"]})
        dec = (m.get("decoupling") or {}).get("decoupling_pct")
        if dec is not None and e["verdict"].get("type") in ("footing", "longue") and (m.get("moving_s") or 0) >= 0.8 * a.long_run_s:
            durability.append({"date": x["date"], "label_id": x["label_id"], "pct": dec, "minutes": m["moving_s"] / 60, "kind": kind})
    for _, r in pr["pace_at_hr"].iterrows():
        eff.append({"date": r["date"].date().isoformat(), "pace": float(r["pace_at_hr"]), "hr": float(r["avg_hr"])})
    ever, recent = hist.best_times(db), hist.best_times(db, (d - timedelta(days=90)).isoformat())
    before = hist.best_times(db, (d - timedelta(days=455)).isoformat(), (d - timedelta(days=365)).isoformat())
    curve = [{"meters": m, "name": n, "ever": ever.get(m), "recent": recent.get(m), "last_year": before.get(m)} for m, n in CURVE if m in ever]
    track = service.goal_track(db, s, pr)
    goal = pr["goal"]
    return {"goal": {**goal.__dict__, "days_left": (goal.day - d).days} if goal else None, "distance_m": pr["distance_m"],
            "distance": gl.distance_label(pr["distance_m"]), "vma": {**vma, "tests": service.vma_tests(db)}, "estimate": pr["estimate"],
            "methods": pr["predictions"], "projection": pr["projection"], "chance": pr["chance"],
            "series": [{"date": x.isoformat(), "time": t} for x, t in pr["prediction_series"]], "track": track,
            "predictions": service.predictions_all(db, s, pr), "fitness": [{k: f[k] for k in ("date", "vo2max", "threshold")} for f in db.fitness()],
            "paces": training_paces(a, vma["retenue"], goal, pr["estimate"], pr["distance_m"]) if vma.get("retenue") else [],
            "reps": [r for r in pr["rep_trend"] if not r["category"].startswith("Sortie longue")], "ref_hr": pr["ref_hr"],
            "efficiency": eff, "durability": durability, "cadence": cadence, "curve": curve,
            "coverage": hist.coverage(db), "correction": pr["correction"], "endurance": pr["endurance"]}


def volume(db: DB, s: Settings, period: str = "1a", sport: str = "run") -> dict:
    df = hist.frame(db, "run" if sport == "run" else "all")
    d = date.today()
    if df.empty:
        return {"empty": True}
    first = df["date"].min().date()
    days = {"1m": 30, "3m": 91, "6m": 182, "1a": 365, "2a": 730}.get(period)
    start = d - timedelta(days=days) if days else first
    cur, w = hist.totals(df, start, d), hist.window(df, start, d)
    prev = hist.totals(df, *hist.previous(start, d)) if days and hist.previous(start, d)[0] >= first - timedelta(days=14) else None
    freq = "W" if (d - start).days <= 400 else "M"
    col = "category" if sport == "run" else "sport"
    bars = []
    if len(w):
        g = w.assign(period=w["date"].dt.to_period(freq).dt.start_time)
        t = g.pivot_table(index="period", columns=col, values="distance_km" if sport == "run" else "hours", aggfunc="sum", fill_value=0)
        full = pd.period_range(start, d, freq=freq).start_time
        t = t.reindex(full, fill_value=0)
        bars = [{"period": ts.date().isoformat(), "values": {k: round(float(v), 2) for k, v in r.items() if v}} for ts, r in t.iterrows()]
    cal0 = _monday(d) - timedelta(weeks=52)
    by_day = df[df["date"].dt.date >= cal0].groupby(df["date"].dt.date).agg(km=("distance_km", "sum"), hours=("hours", "sum"), n=("label_id", "count"))
    years = {}
    for y in sorted(df["date"].dt.year.unique())[-4:]:
        g = df[df["date"].dt.year == y].groupby(df["date"].dt.dayofyear)["distance_km"].sum()
        last = d.timetuple().tm_yday if y == d.year else 365
        years[int(y)] = [round(float(v), 1) for v in g.reindex(range(1, last + 1), fill_value=0).cumsum()][::7]
    weeks_run = {_monday(x) for x in df["date"].dt.date}
    streak, wk = 0, _monday(d)
    if wk not in weeks_run:  # the current week may not have started yet
        wk -= timedelta(weeks=1)
    while wk in weeks_run:
        streak, wk = streak + 1, wk - timedelta(weeks=1)
    rec = hist.records(df)
    prs = hist.personal_records(db)
    year = {r["meters"]: r for r in hist.personal_records(db, f"{d.year}-01-01")}
    tracks = [x["track"] for x in (_thumb(r, db, 60) for r in service.sessions(db, (d - start).days, sports=sport)) if len(x["track"]) > 5][:400]
    return {"start": start.isoformat(), "first": first.isoformat(), "freq": freq, "unit": "km" if sport == "run" else "h",
            "now": {k: v for k, v in cur.items() if k != "longest"}, "previous": {k: v for k, v in prev.items() if k != "longest"} if prev else None,
            "bars": bars, "calendar": {"start": cal0.isoformat(), "days": {k.isoformat(): {"km": round(float(r["km"]), 1), "h": round(float(r["hours"]), 2), "n": int(r["n"])}
                                                                           for k, r in by_day.iterrows()}},
            "years": years, "per_year": hist.per_year(df).drop(columns="secs").to_dict("records"), "streak": streak,
            "records": {"longest": {"km": float(rec["longest"]["distance_km"]), "date": rec["longest"]["date"].date().isoformat(), "label_id": rec["longest"]["label_id"]},
                        "best_week": {"date": rec["best_week"][0].isoformat(), "km": rec["best_week"][1]},
                        "best_month": {"date": rec["best_month"][0].isoformat(), "km": rec["best_month"][1]},
                        "total_km": rec["total_km"], "total": rec["total_sessions"]},
            "prs": [{**p, "year": year.get(p["meters"])} for p in prs], "coverage": hist.coverage(db), "by_sport": [{"sport": k, "n": int(len(g)), "hours": float(g["hours"].sum()), "km": float(g["distance_km"].sum())}
                                     for k, g in w.groupby("sport")] if sport != "run" else None, "tracks": tracks}


# ---- plan ---------------------------------------------------------------------------------------------------

def pending(db: DB) -> dict:
    """Plan changes waiting to be confirmed, by date. Those whose day went by are dropped."""
    items = json.loads(db.get_meta("plan_pending") or "{}")
    return {k: v for k, v in items.items() if k >= date.today().isoformat()}


def effective(day: dict, waiting: dict) -> list[dict]:
    ch = waiting.get(day["date"])
    return [c for c in ch["after"] if c.get("sportType") != 4] if ch else plan_edit.day_courses(day)


def draft_row(x: dict) -> dict:
    prm, pl = x["params"], x["plan"]
    return {"id": x["id"], "name": prm["name"], "status": x["status"], "start": pl["start"], "weeks": pl["weeks"], "end": prm["race_date"],
            "program": pb.PROGRAMS.get(prm.get("program", "course"), ""), "creatable_from": pb.creatable_from(x).isoformat()}


def plan(db: DB, s: Settings, monday: date | None = None) -> dict:
    meta, waiting, d = service.plan_meta(db), pending(db), date.today()
    cur, vma = _monday(d), vma_now(db, s)
    out = {"plan": None, "today": d.isoformat(), "drafts": [draft_row(x) for x in pb.drafts(db)], "coros": coros.connected(s),
           "pending": [{"date": k, "before": plan_edit.describe(v["before"]), "after": plan_edit.describe(v["after"]), "reason": v["reason"]}
                       for k, v in sorted(waiting.items())]}
    first = cur - timedelta(weeks=8)
    last = cur + timedelta(weeks=2)
    if meta:
        mine = next((x for x in plans.view(db) if x["current"]), None)
        out["plan"] = {"name": meta["name"], "start": meta["start"], "end": meta["end"], "local": plan_edit.is_local(meta),
                       "ref": mine and mine["ref"], "counted": bool(mine and mine["counted"]), "abandoned": mine and mine["abandoned"],
                       "over": meta["end"] < d.isoformat(),
                       "phases": [{k: p.get(k) for k in ("name", "start", "end", "weeks")} for p in meta["phases"]]}
        first = min(first, _monday(date.fromisoformat(meta["start"])) - timedelta(weeks=2))
        last = max(cur, _monday(date.fromisoformat(meta["end"])))
        from coach import plan_ops
        out |= plan_ops.usual_days(db, s)
        out["suggestions"] = [{"title": x["title"], "why": x["why"], "days": len(x["changes"])} for x in plan_edit.suggestions(db, s)]
    done: dict[date, float] = {}
    for x in db.activities(first.isoformat()):
        k = _monday(date.fromisoformat(x["date"]))
        done[k] = done.get(k, 0) + (x["distance_km"] or 0)
    planned: dict[date, float] = {}
    for x in db.plan_days(first.isoformat()):
        k = _monday(date.fromisoformat(x["date"]))
        planned[k] = planned.get(k, 0) + sum(plan_edit.course_km(c) for c in effective(x, waiting))
    weeks, k = [], first
    while k <= last:
        phase = next((p["name"] for p in (meta or {}).get("phases", []) if p.get("start") and p["start"] <= k.isoformat() <= (p.get("end") or "9999")), None)
        weeks.append({"start": k.isoformat(), "done": done.get(k, 0), "planned": planned.get(k), "phase": phase, "current": k == cur})
        k += timedelta(weeks=1)
    out["weeks"] = weeks
    if meta and not out["plan"]["over"]:
        # the whole plan, week by week: one look says what was done and what comes
        k, out["calendar"] = _monday(date.fromisoformat(meta["start"])), []
        while k <= last:
            w = week(db, s, k, waiting, vma)
            w |= {"no": len(out["calendar"]) + 1, "current": k == cur, "past": k < cur,
                  "phase": next((p["name"] for p in meta["phases"] if p.get("start") and p["start"] <= k.isoformat() <= (p.get("end") or "9999")), None)}
            out["calendar"].append(w)
            k += timedelta(weeks=1)
        due = [x for w in out["calendar"] for x in w["days"] if x["planned"] and x["counted"] and (x["date"] < d.isoformat() or x["status"] == "faite")]
        out["follow"] = {"due": len(due), "done": sum(x["status"] == "faite" for x in due), "km": sum(w["done_km"] for w in out["calendar"]),
                         "km_due": sum(x["planned_km"] for x in due), "sessions": sum(w["n_planned"] for w in out["calendar"])}
    out["week"] = week(db, s, min(max(monday or cur, first), last), waiting, vma)
    out["free"] = free_rows(free.upcoming(db, 120), service.athlete(db, s), vma)
    out["plans"] = plans.view(db)
    out["history"] = [{"at": h["created_at"], "date": h["date"], "before": plan_edit.describe(h["before"]), "after": plan_edit.describe(h["after"]),
                       "reason": h["reason"], "status": h["status"]} for h in db.plan_changes(30)]
    return out


# ---- settings -----------------------------------------------------------------------------------------------

def objective(db: DB, s: Settings) -> dict:
    """The goals, and for the race being prepared: today's level, the projection and the chances of the time aimed at."""
    from coach import plan_ops
    pr, d = service.progress(db, s), date.today()
    main = goal_card(db, s, pr)
    recent = db.activities((d - timedelta(days=56)).isoformat())
    longest = max(recent, key=lambda x: x["distance_km"] or 0, default=None)
    rows = []
    for g in gl.all_goals(db, s):
        past = bool(g.is_race and g.day and g.day < d)
        rows.append({**g.__dict__, "is_race": g.is_race, "kind_fr": gl.KINDS[g.kind], "past": past, "main": bool(main and g.id == main["id"]),
                     "time_s": gl.result(db, g) if past else None,
                     "progress": None if g.is_race else gl.progress(db, g, pr["vma"].get("retenue"))})
    return {"goal": main, "goals": rows, "kinds": gl.KINDS, "units": gl.UNITS, "track": service.goal_track(db, s, pr),
            "methods": pr["predictions"] if main and main["is_race"] else {}, "week_km": pr["endurance"], "correction": pr["correction"],
            "longest": {"km": longest["distance_km"], "date": longest["date"], "label_id": longest["label_id"]} if longest else None,
            "plan": bool(db.plan_days(d.isoformat())), "plan_race": plan_ops.race_in_plan(db)}


def settings(db: DB, s: Settings) -> dict:
    a, p = service.athlete(db, s), pf.load(db)
    pace_b = a.pace_zone_bounds()
    return {"profile": p.__dict__, "values": {"hr_max": a.hr_max, "hr_rest": a.hr_rest, "lthr": a.lt_hr, "threshold_pace": a.threshold_pace},
            "sources": service.sources(db, s), "zone_methods": pf.ZONE_METHODS,
            "zones": [{"name": n, "hr_lo": lo, "hr_hi": hi, "fast": pf_, "slow": ps} for (n, lo, hi), (_, pf_, ps) in zip(a.hr_zone_bounds(), pace_b)],
            "coros": {"connected": coros.connected(s), "region": s.coros_region},
            "tests": service.vma_tests(db), "test_kinds": prog.TEST_KINDS,
            "counts": {"activities": len(db.activities(sports="all")), "detailed": len(db.analyses()), "nights": len(db.sleep())}}
