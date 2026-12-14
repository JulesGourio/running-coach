"""What the app can do to the plan: each operation gives changes to review, kept in the database until they are sent."""
from __future__ import annotations

import json
from datetime import date, timedelta

from coach import goals as gl
from coach import plan_builder as pb
from coach import plan_edit as pe
from coach import screens, service
from coach import workouts as wk
from coach.config import Settings
from coach.db import DB


def context(db: DB, s: Settings) -> dict:
    """Paces every workout is written with."""
    a, pr = service.athlete(db, s), service.progress(db, s)
    vma = pr["vma"].get("retenue") or 1000 / (a.threshold_pace * 0.87)
    goal = pr["goal"]
    paces = pe.default_paces(a, vma, goal.target_a if goal else None, goal.target_b if goal else None, pr["distance_m"])
    return {"a": a, "vma": vma, "threshold": a.threshold_pace, "goal_pace": sum(paces["allure"]) / 2, "paces": paces, "goal": goal,
            "race": gl.distance_label(pr["distance_m"])}


def day_row(db: DB, day: str) -> dict:
    row = next(iter(db.plan_days(day, day)), None)
    if not row:
        raise pe.PlanError("Ce jour n'est pas dans le plan en cours.")
    if day < date.today().isoformat() or pe.day_is_done(row) or db.activities(day, day):
        raise pe.PlanError("Jour passé ou déjà couru : il ne se modifie plus.")
    return row


def _pair(v, default) -> tuple[int, int]:
    if not v:
        return round(default[0]), round(default[1])
    lo, hi = sorted((int(v[0]), int(v[1])))
    if not 120 <= lo <= hi <= 1499:
        raise pe.PlanError("Allure entre 2:00 et 24:59/km.")
    return lo, hi


def template(name: str, prm: dict, c: dict) -> dict:
    if name not in pe.TEMPLATES:
        raise pe.PlanError(f"Modèle inconnu : {name}")
    p = {k: prm[k] for k in ("km", "fast_km", "reps", "rep_m", "blocks", "block_min", "rec", "rec_unit", "strides") if prm.get(k) not in (None, "")}
    for k, v in p.items():
        if k != "rec_unit":
            p[k] = float(v)
            if not 0 < p[k] <= 6000:
                raise pe.PlanError("Valeur hors limites.")
    base = c["paces"]
    key = {"vma": "vma_short" if p.get("rep_m", 400) <= 500 else "vma_long", "seuil": "seuil", "allure": "allure"}.get(name)
    if name == "longue_allure":
        key = "allure" if (c["goal"] and c["goal"].distance_m > 15000) else "seuil"
    p["easy"] = _pair(prm.get("easy"), base["easy"])
    if key:
        p["pace"] = _pair(prm.get("pace"), base[key])
    p["vma_guess"] = (round(1000 / (c["vma"] * 1.06)), round(1000 / (c["vma"] * 0.97)))
    p["race"] = c["race"]
    defaults = {"footing": {"km": 8}, "footing_acc": {"km": 8}, "longue": {"km": 14}, "longue_allure": {"km": 14, "fast_km": 4},
                "vma": {"reps": 8, "rep_m": 400, "rec": 75, "rec_unit": "s"}, "seuil": {"blocks": 3, "block_min": 10, "rec": 120},
                "allure": {"reps": 5, "rep_m": 1000, "rec": 90, "rec_unit": "s"}}
    return pe.build(name, {**defaults.get(name, {}), **p})


def custom_workout(prm: dict) -> wk.Workout:
    try:
        w = wk.by_key(prm["key"])
    except (StopIteration, KeyError):
        raise pe.PlanError("Séance inconnue.") from None
    if w.ladder or w.category == "Reprise":
        return w
    num = {k: float(prm[k]) for k in ("value", "lo", "hi", "rec", "set_rec_s") if prm.get(k) not in (None, "")}
    ints = {k: int(prm[k]) for k in ("reps", "sets") if prm.get(k) not in (None, "")}
    if not (1 <= ints.get("reps", 1) <= 20 and 1 <= ints.get("sets", 1) <= 5 and 10 <= num.get("value", 10) <= 15000 and 0 <= num.get("rec", 0) <= 900):
        raise pe.PlanError("Séance hors limites (20 répétitions et 5 séries au plus).")
    return wk.customise(w, **num, **ints, rec_unit=prm.get("rec_unit") if prm.get("rec_unit") in ("s", "m") else None)


def workout(prm: dict, c: dict) -> dict:
    return wk.build(custom_workout(prm), c["vma"], c["threshold"], c["goal_pace"], c["paces"]["easy"], walk=bool(prm.get("walk")), race=c["race"])


def operation(db: DB, s: Settings, day: str, op: dict) -> list[dict]:
    """Changes asked for a day: {"type": "adjust" | "template" | "workout" | "swap" | "race", …}."""
    row, waiting, c = day_row(db, day), screens.pending(db), context(db, s)
    cur, kind = screens.effective(row, waiting), op.get("type")
    if kind == "adjust":
        vol, shift = float(op.get("volume_pct", 100)), int(op.get("shift_s", 0))
        if not (50 <= vol <= 150 and -30 <= shift <= 30):
            raise pe.PlanError("Volume entre 50 et 150 %, allures entre -30 et +30 s/km.")
        why = ([f"volume {vol:.0f} %"] if vol != 100 else []) + ([f"allures {shift:+d} s/km"] if shift else [])
        out = [pe.make_change(row, [pe.shift_paces(pe.scale(x, vol / 100), shift, c["threshold"]) for x in cur] or [pe.REST],
                              "Ajustement : " + ", ".join(why or ["aucun"]))]
    elif kind == "template":
        out = [pe.make_change(row, [template(op.get("template", ""), op.get("params") or {}, c)], f"Remplacée : {pe.TEMPLATES[op['template']]}")]
    elif kind == "workout":
        new = workout(op.get("params") or {}, c)
        out = [pe.make_change(row, [new], f"Séance type : {new['courseName']}")]
    elif kind == "swap":
        other = day_row(db, str(op.get("with")))
        out = [pe.make_change(row, screens.effective(other, waiting) or [pe.REST], "Séances interverties"),
               pe.make_change(other, cur or [pe.REST], "Séances interverties")]
    else:
        raise pe.PlanError("Opération inconnue.")
    _validate(out)
    return out


def bulk(db: DB, s: Settings, scope: str, monday: date, only_quality: bool, volume_pct: float, shift_s: int) -> list[dict]:
    """The same adjustment on a week, or on every week left."""
    today, waiting, thr = date.today().isoformat(), screens.pending(db), service.athlete(db, s).threshold_pace
    if not (50 <= volume_pct <= 150 and -30 <= shift_s <= 30):
        raise pe.PlanError("Volume entre 50 et 150 %, allures entre -30 et +30 s/km.")
    rows = db.plan_days(max(today, monday.isoformat()) if scope == "week" else today,
                        (monday + timedelta(days=6)).isoformat() if scope == "week" else None)
    ran = {a["date"] for a in db.activities(today)}
    why = ", ".join(([f"volume {volume_pct:.0f} %"] if volume_pct != 100 else []) + ([f"allures {shift_s:+d} s/km"] if shift_s else []))
    out = []
    for row in rows:
        cur = screens.effective(row, waiting)
        race = any(c["courseName"].startswith("COURSE") for c in cur)
        if (not cur or race or pe.day_is_done(row) or row["date"] in ran
                or (only_quality and not any(pe.is_quality_course(c, thr) for c in cur))):
            continue
        out.append(pe.make_change(row, [pe.shift_paces(pe.scale(c, volume_pct / 100), shift_s, thr) for c in cur],
                                  f"{'Semaine ajustée' if scope == 'week' else 'Plan ajusté'} : {why}"))
    _validate(out)
    return out


def _validate(changes: list[dict]) -> None:
    errs = [e for ch in changes for c in ch["after"] for e in pe.validate(c)]
    if errs:
        raise pe.PlanError(" ; ".join(errs[:5]))


def queue(db: DB, changes: list[dict]) -> int:
    waiting = screens.pending(db)
    for ch in changes:
        pe.queue_change(waiting, ch)
    db.set_meta("plan_pending", json.dumps(waiting))
    return len(waiting)


def unqueue(db: DB, day: str | None = None) -> int:
    waiting = screens.pending(db) if day else {}
    waiting.pop(day, None)
    db.set_meta("plan_pending", json.dumps(waiting))
    return len(waiting)


async def push(db: DB, s: Settings, client=None) -> dict:
    res = await pe.push_changes(s, db, sorted(screens.pending(db).values(), key=lambda c: c["date"]), client)
    db.set_meta("plan_pending", "{}")
    return res


def library(db: DB, s: Settings, vma_kmh: float | None = None, walk: bool = False) -> dict:
    c = context(db, s)
    if vma_kmh:
        if not 6 <= vma_kmh <= 26:
            raise pe.PlanError("VMA entre 6 et 26 km/h.")
        c["vma"] = vma_kmh / 3.6
    items = []
    for w in wk.CATALOG:
        sm = wk.summary(w, c["vma"], c["threshold"], c["goal_pace"], c["paces"]["easy"], walk)
        items.append({"key": w.key, "category": w.category, "name": wk.name_of(w, c["race"]), "objective": w.objective, "intensity": w.intensity,
                      "editable": not w.ladder and w.category != "Reprise", "fast": sm["pace"][0], "slow": sm["pace"][1],
                      "per_rep": sm["per_rep"], "recovery": sm["rec"], "km": sm["total_m"] / 1000, "work_km": sm["work_m"] / 1000, "time_s": sm["total_s"],
                      "params": {"reps": w.reps, "unit": w.unit, "value": w.value, "lo": w.lo, "hi": w.hi, "rec": w.rec, "rec_unit": w.rec_unit,
                                 "sets": w.sets, "set_rec_s": w.set_rec_s}})
    return {"categories": wk.CATEGORIES, "items": items, "vma_kmh": c["vma"] * 3.6, "goal_pace": c["goal_pace"], "race": c["race"],
            "days": [{"date": d["date"], "what": pe.describe(screens.effective(d, screens.pending(db)))}
                     for d in db.plan_days(date.today().isoformat(), (date.today() + timedelta(days=60)).isoformat()) if not pe.day_is_done(d)]}


def draft_params(db: DB, s: Settings, prm: dict) -> pb.Params:
    c = context(db, s)
    num = lambda k, d=None: float(prm[k]) if prm.get(k) not in (None, "") else d  # noqa: E731
    try:
        end = date.fromisoformat(str(prm.get("date")))
    except ValueError:
        raise pe.PlanError("Date requise.") from None
    if end <= date.today():
        raise pe.PlanError("La date doit être à venir.")
    program = prm.get("program") or "course"
    dist = num("distance_m", 10000.0)
    vma = num("vma_kmh", c["vma"] * 3.6) / 3.6
    goal = str(prm.get("goal") or "").strip() or gl.distance_label(dist)
    name = str(prm.get("name") or "").strip() or (f"{goal} - {end:%d/%m/%Y}" if program in pb.RACES else f"{pb.PROGRAMS.get(program, 'Plan')} - {end:%d/%m/%Y}")
    start_km = num("start_km", 30.0)
    return pb.Params(name=name[:80], goal=goal[:60], program=program, race_date=end, weeks=int(num("weeks", 10)), distance_m=dist,
                     ascent_m=num("ascent_m", 0.0), run_days=sorted({int(x) for x in prm.get("run_days") or [1, 3, 6]}), quality=int(num("quality", 2)),
                     start_km=start_km, peak_km=max(start_km, num("peak_km", start_km)) if program in ("maintien", "reprise") else num("peak_km", start_km * 1.4),
                     vma=vma, threshold_pace=c["threshold"], goal_time=num("goal_time"), long_day=int(num("long_day", 6)))


def draft_view(db: DB, s: Settings, plan: dict) -> dict:
    """A plan week by week, for the generator's preview and for a saved draft."""
    a = service.athlete(db, s)
    start, weeks = date.fromisoformat(plan["start"]), []
    for i in range(plan["weeks"]):
        ws = start + timedelta(weeks=i)
        days = [(ws + timedelta(days=k)).isoformat() for k in range(7)]
        phase = next((p["name"] for p in plan["phases"] if p["start"] <= ws.isoformat() <= p["end"]), "")
        cells = [{"date": d, "courses": screens._courses(plan["days"].get(d, []), a)} for d in days]
        weeks.append({"start": ws.isoformat(), "phase": phase, "days": cells, "km": sum(c["km"] for x in cells for c in x["courses"])})
    return {"start": plan["start"], "weeks": weeks, "phases": plan["phases"], "overview": plan["overview"]}


def generator_defaults(db: DB, s: Settings) -> dict:
    """Starting values drawn from what the athlete has been doing, not from a typical runner."""
    from coach import profile as pf
    p, c, today = pf.load(db), context(db, s), date.today()
    monday = today - timedelta(days=today.weekday())
    acts = db.activities((monday - timedelta(weeks=6)).isoformat(), (monday - timedelta(days=1)).isoformat())
    km = sorted(sum(a["distance_km"] or 0 for a in acts if (monday - timedelta(weeks=i + 1)).isoformat() <= a["date"] < (monday - timedelta(weeks=i)).isoformat())
                for i in range(6))
    usual = (km[2] + km[3]) / 2
    g = c["goal"]
    start_km = max(8, round(usual)) if usual else 15
    days = len(p.run_days)
    weeks = 10 if not g else max(4, min(30, (g.day - monday).days // 7 + 1))
    end = g.day if g else monday + timedelta(weeks=10, days=6)
    return {"programs": pb.PROGRAMS, "weekdays": pb.WEEKDAYS, "program": g.kind if g else "foncier", "date": end.isoformat(), "weeks": min(weeks, 16),
            "distance_m": g.distance_m if g else p.ref_distance_m, "ascent_m": g.ascent_m if g else 0, "goal": g.label if g else "",
            "goal_time": (g.target_b or g.target_a) if g else None, "run_days": p.run_days, "long_day": p.long_day,
            "quality": 1 if days <= 3 else 2, "start_km": start_km, "peak_km": round(start_km * 1.4), "vma_kmh": round(c["vma"] * 3.6, 1),
            "usual_km": usual}
