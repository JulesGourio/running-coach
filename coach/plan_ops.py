"""What the app can do to the plan: each operation gives changes to review, kept in the database until they are sent."""
from __future__ import annotations

import asyncio
import copy
import json
import re
from collections import Counter
from datetime import date, timedelta

from coach import goals as gl
from coach import plan_builder as pb
from coach import plan_edit as pe
from coach import screens, service
from coach import workouts as wk
from coach.config import Settings
from coach.db import DB
from coach.text import fpace


def context(db: DB, s: Settings) -> dict:
    """Paces every workout is written with."""
    a, pr = service.athlete(db, s), service.progress(db, s)
    vma = pr["vma"].get("retenue") or 1000 / (a.threshold_pace * 0.87)
    goal = pr["goal"]
    paces = pe.default_paces(a, vma, goal.target_s if goal else None, pr["distance_m"])
    return {"a": a, "vma": vma, "threshold": a.threshold_pace, "goal_pace": sum(paces["allure"]) / 2, "paces": paces, "goal": goal,
            "race": gl.distance_label(pr["distance_m"]), "vma_info": pr["vma"]}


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
    level = int(prm.get("level") or 0)
    if level not in wk.LEVELS:
        raise pe.PlanError("Difficulté inconnue.")
    if w.ladder or w.category == "Reprise":
        return wk.at_level(w, level)
    num = {k: float(prm[k]) for k in ("value", "lo", "hi", "rec", "set_rec_s") if prm.get(k) not in (None, "")}
    ints = {k: int(prm[k]) for k in ("reps", "sets") if prm.get(k) not in (None, "")}
    if not (1 <= ints.get("reps", 1) <= 20 and 1 <= ints.get("sets", 1) <= 5 and 10 <= num.get("value", 10) <= 15000 and 0 <= num.get("rec", 0) <= 900):
        raise pe.PlanError("Séance hors limites (20 répétitions et 5 séries au plus).")
    return wk.at_level(wk.customise(w, **num, **ints, rec_unit=prm.get("rec_unit") if prm.get("rec_unit") in ("s", "m") else None), level)


def workout(prm: dict, c: dict) -> dict:
    """A catalogue session with its settings. `vma_kmh`: a VMA the athlete typed in the catalogue screen for these paces
    (the training VMA otherwise)."""
    if prm.get("vma_kmh") not in (None, ""):
        v = float(prm["vma_kmh"])
        if not 6 <= v <= 26:
            raise pe.PlanError("VMA entre 6 et 26 km/h.")
        c = {**c, "vma": v / 3.6}
    return wk.build(custom_workout(prm), c["vma"], c["threshold"], c["goal_pace"], c["paces"]["easy"], walk=bool(prm.get("walk")), race=c["race"])


def _is_race(courses: list[dict]) -> bool:
    return any(c["courseName"].startswith("COURSE") for c in courses)


def edit(days: dict[str, list[dict]], day: str, op: dict, c: dict) -> tuple[dict[str, list[dict]], str]:
    """What an operation makes of the days it touches ({date: sessions}), and what to call it. `days` holds the day, and
    the other one for a swap. The same rules serve the plan in progress and the drafts. Operations: "adjust", "template"
    and "workout" (the session is replaced), "add" (one more that day), "remove", "swap" (moves it if the other day is free)."""
    cur, kind, i = [x for x in days[day] if x.get("sportType") != 4], op.get("type"), op.get("index")
    if kind in ("swap", "remove") and (_is_race(cur) or _is_race(days.get(op.get("with"), []))):
        raise pe.PlanError("La course reste à sa date : change-la dans Objectif, puis refais le plan.")
    if i is not None and not 0 <= int(i) < len(cur):
        raise pe.PlanError("Cette séance n'est plus là.")
    if kind == "adjust":
        vol, shift = float(op.get("volume_pct", 100)), int(op.get("shift_s", 0))
        if not (50 <= vol <= 150 and -30 <= shift <= 30):
            raise pe.PlanError("Volume entre 50 et 150 %, allures entre -30 et +30 s/km.")
        why = ([f"volume {vol:.0f} %"] if vol != 100 else []) + ([f"allures {shift:+d} s/km"] if shift else [])
        return ({day: [pe.shift_paces(pe.scale(x, vol / 100), shift, c["threshold"]) if i is None or k == int(i) else x for k, x in enumerate(cur)]}, "Ajustement : " + ", ".join(why or ["aucun"]))
    if kind in ("template", "workout", "add"):
        use = op.get("use") or ("workout" if kind == "workout" else "template")
        new = workout(op.get("params") or {}, c) if use == "workout" else template(op.get("template", ""), op.get("params") or {}, c)
        if kind == "add" and len(cur) >= 3:
            raise pe.PlanError("Trois séances le même jour, c'est déjà beaucoup.")
        rest = [] if i is None or new.get("sportType") == 4 else cur
        after = [*cur, new] if kind == "add" else [new if k == int(i) else x for k, x in enumerate(rest)] or [new]
        return {day: after}, f"{'Ajoutée' if kind == 'add' else 'Remplacée'} : {new['courseName']}"
    if kind == "remove":
        return {day: [x for k, x in enumerate(cur) if i is not None and k != int(i)]}, "Séance retirée"
    if kind == "swap":
        o = str(op.get("with"))
        if o == day or o not in days:
            raise pe.PlanError("Choisis un autre jour.")
        there = [x for x in days[o] if x.get("sportType") != 4]
        if i is not None and len(cur) > 1:  # only one of the sessions of the day leaves
            return {day: [x for k, x in enumerate(cur) if k != int(i)], o: [*there, cur[int(i)]]}, "Séance déplacée"
        return {day: there, o: cur}, "Séances échangées" if there and cur else "Séance déplacée"
    raise pe.PlanError("Opération inconnue.")


def operation(db: DB, s: Settings, day: str, op: dict) -> list[dict]:
    """Changes asked for a day of the plan in progress (see `edit`)."""
    waiting = screens.pending(db)
    rows = {day: day_row(db, day)}
    if op.get("type") == "swap":
        rows[str(op.get("with"))] = day_row(db, str(op.get("with")))
    after, why = edit({d: screens.effective(r, waiting) for d, r in rows.items()}, day, op, context(db, s))
    out = [pe.make_change(rows[d], cs, why) for d, cs in after.items()]
    _validate(out)
    return out


def _open_rows(db: DB, since: str) -> list[dict]:
    """Days of the plan that can still change."""
    ran = {a["date"] for a in db.activities(date.today().isoformat())}
    return [r for r in db.plan_days(max(since, date.today().isoformat())) if not pe.day_is_done(r) and r["date"] not in ran]


HARD_NAME = re.compile(r"(VMA|Seuil|Tempo|Allure|Côtes|Fartlek|Test)\b")
EASY_NAME = re.compile(r"(Footing|Récup|\d+ × \d+ min de course)")


def arrange(sessions: list[dict], run_days: list[int], long_day: int, threshold: float, easy: tuple[int, int]) -> dict[int, list[dict]]:
    """Sessions of a week spread over other weekdays: long run on its day, hard sessions far apart, easy runs in between.
    With fewer days the easiest sessions go; with more, the easy kilometres are shared by more footings (never under 4 km),
    so the week keeps about the same volume."""
    size = lambda c: pe.course_km(c)  # noqa: E731
    long = max((c for c in sessions if c["courseName"].startswith("Sortie longue")), key=size, default=None)
    # the name says it first: a footing with strides is not a hard session, a tempo is
    hard = [c for c in sessions if c is not long and (HARD_NAME.match(c["courseName"]) or not EASY_NAME.match(c["courseName"])
                                                       and pe.is_quality_course(c, threshold))]
    soft = sorted((c for c in sessions if c is not long and c not in hard), key=size, reverse=True)
    room = len(run_days) - (1 if long else 0)
    hard = hard[:room]
    soft = soft[:room - len(hard)]
    extra = room - len(hard) - len(soft)
    if extra > 0:
        base = lambda c: re.match(r"Footing ([\d,]+) km( \+ accélérations)?$", c["courseName"])  # noqa: E731
        foot = [c for c in soft if base(c)]
        pool = sum(float(base(c).group(1).replace(",", ".")) for c in foot)
        km = max(4.0, round(pool / (len(foot) + extra) * 2) / 2) if pool else 6.0
        soft = [pe.build("footing_acc" if base(c).group(2) else "footing", {"km": km, "easy": easy}) if c in foot else c for c in soft]
        soft += [pe.build("footing", {"km": km, "easy": easy}) for _ in range(extra)]
        # the 4 km a footing needs at least come out of the long run when the easy kilometres don't suffice (15 % at most)
        grown = (len(foot) + extra) * km - pool
        m = long and re.match(r"Sortie longue ([\d,]+) km$", long["courseName"])
        if grown > 0 and m:
            was = float(m.group(1).replace(",", "."))
            long = pe.build("longue", {"km": round(max(was * 0.85, was - grown) * 2) / 2, "easy": easy})
    last = long_day if long_day in run_days else run_days[-1]
    free = [d for d in run_days if d != last or not long]
    out = {last: [long]} if long else {}
    for d, c in zip(pb._quality_days(free, last, len(hard)), hard):
        out[d] = [c]
    for d, c in zip([d for d in free if d not in out], soft):
        out[d] = [c]
    return out


def change_days(db: DB, s: Settings, run_days: list[int], long_day: int, sessions: int | None = None, sessions_end: int | None = None,
                any_days: bool = False) -> list[dict]:
    """The rest of the plan on other weekdays, from next week on; race week stays as it is. `sessions` runs a week (all the
    days given by default), growing to `sessions_end` over the weeks left; with `any_days`, the app chooses the days."""
    allowed = list(range(7)) if any_days else sorted({int(d) for d in run_days})
    if not set(allowed) <= set(range(7)) or not 0 <= long_day <= 6:
        raise pe.PlanError("Jours inconnus.")
    a = int(sessions or len(allowed))
    b = int(sessions_end or a)
    if not (2 <= a <= 7 and 2 <= b <= 7):
        raise pe.PlanError("Entre 2 et 7 séances par semaine.")
    if max(a, b) > len(allowed):
        raise pe.PlanError(f"Choisis au moins {max(a, b)} jours de course." if not any_days or len(allowed) < 2 else "Jours inconnus.")
    today, waiting, c = date.today(), screens.pending(db), context(db, s)
    weeks: dict[date, list[dict]] = {}
    for r in _open_rows(db, (today + timedelta(days=7 - today.weekday())).isoformat()):
        d = date.fromisoformat(r["date"])
        weeks.setdefault(d - timedelta(days=d.weekday()), []).append(r)
    full = [(m, rows) for m, rows in sorted(weeks.items()) if len(rows) == 7]
    out = []
    for i, (monday, rows) in enumerate(full):
        cur = {r["date"]: [x for x in screens.effective(r, waiting) if x.get("sportType") != 4] for r in rows}
        sessions_ = [x for cs in cur.values() for x in cs]
        if not sessions_ or _is_race(sessions_):
            continue
        n = round(a + (b - a) * min(1.0, i / max(1, (len(full) - 2) * 0.75)))
        now = {date.fromisoformat(d).weekday(): cs for d, cs in cur.items() if cs}
        days = pb.pick_days(n, allowed, long_day, [] if any_days else list(now))
        long = [d for d, cs in now.items() if any(x["courseName"].startswith("Sortie longue") for x in cs)]
        if sorted(now) == days and long in ([], [long_day]):
            continue  # already on these days
        new = arrange(sessions_, days, long_day, c["threshold"], c["paces"]["easy"])
        for r in rows:
            after = new.get(date.fromisoformat(r["date"]).weekday(), [])
            if after != cur[r["date"]]:
                out.append(pe.make_change(r, after, "Séances de la semaine changées"))
    if not out:
        raise pe.PlanError("Rien à changer : il n'y a plus de semaine complète avant la course, ou les séances sont déjà ainsi.")
    _validate(out)
    return out


def usual_days(db: DB, s: Settings) -> dict:
    """The weekdays the rest of the plan runs on, the one of its long run and the runs a week; the profile when the plan
    does not say."""
    from coach import profile as pf
    used, longs, per = Counter(), Counter(), Counter()
    rows = _open_rows(db, date.today().isoformat())
    for r in rows:
        names = [c["courseName"] for c in pe.day_courses(r)]
        d = date.fromisoformat(r["date"])
        used[d.weekday()] += bool(names)
        longs[d.weekday()] += any(n.startswith("Sortie longue") for n in names)
        per[d - timedelta(days=d.weekday())] += bool(names)
    p = pf.load(db)
    days = sorted(d for d, n in used.items() if n and n >= len(rows) / 7 * 0.4)
    long = longs.most_common(1)
    counts = [n for _, n in sorted(per.items())][:-1] or [len(p.run_days)]  # race week aside
    return {"run_days": days or list(p.run_days), "long_day": long[0][0] if long and long[0][1] else p.long_day, "any_days": p.any_days,
            "sessions": max(2, min(7, counts[0])), "sessions_end": max(2, min(7, max(counts)))}


RACE_TEXT = re.compile(r"objectif [\d:]+ soit \d+:\d\d/km")


def race_in_plan(db: DB) -> dict | None:
    """The race the plan in progress leads to, and the time its paces were written for."""
    waiting = screens.pending(db)
    for r in _open_rows(db, date.today().isoformat()):
        for c in screens.effective(r, waiting):
            if c["courseName"].startswith("COURSE"):
                secs = [x for x in c["sections"] if x.get("targetType") == 1 and x.get("intensityValueStart")]
                m = sum(x["targetValue"] for x in secs)
                if m:
                    t = sum(x["targetValue"] / 1000 * (x["intensityValueStart"] + x["intensityValueEnd"]) / 2 for x in secs)
                    return {"date": r["date"], "distance_m": m, "pace": t / m * 1000, "time_s": t}
    return None


def retarget(db: DB, s: Settings, time_s: float) -> list[dict]:
    """The rest of the plan for another race time: the race and the sessions at race pace move by the same number of
    seconds a kilometre. VMA, threshold and easy paces follow the athlete's level, not the goal: they stay."""
    race, waiting, thr = race_in_plan(db), screens.pending(db), service.athlete(db, s).threshold_pace
    if not race:
        raise pe.PlanError("Le plan en cours ne mène pas à une course.")
    pace = time_s / race["distance_m"] * 1000
    if not 120 <= pace <= 1400:
        raise pe.PlanError("Ce temps donne une allure impossible sur cette distance.")
    shift, out = round(pace) - round(race["pace"]), []
    if not shift:
        return []
    for r in _open_rows(db, date.today().isoformat()):
        cur = screens.effective(r, waiting)
        new = [_race_pace(c, shift, race["pace"], thr, time_s) for c in cur]
        if new != cur:
            out.append(pe.make_change(r, new, f"Temps visé : {pb.hms(time_s)}"))
    _validate(out)
    return out


def _race_pace(course: dict, shift: int, old: float, thr: float, time_s: float) -> dict:
    name = course.get("courseName") or ""
    race = name.startswith("COURSE")
    if not race and not name.startswith(("Allure", "Sortie longue")):
        return course
    c, texts = copy.deepcopy(course), {}

    def walk(secs: list[dict]) -> None:
        for x in secs:
            if x.get("intervalGroup"):
                walk(x.get("sets") or [])
            elif x.get("sectionType") == 2 and x.get("intensityValueStart"):
                lo, hi = x["intensityValueStart"], x["intensityValueEnd"]
                if race or (abs((lo + hi) / 2 - old) <= 7 and hi < thr * 1.3 and hi - lo <= 14):
                    x["intensityValueStart"], x["intensityValueEnd"] = lo + shift, hi + shift
                    texts.update({fpace(lo): fpace(lo + shift), fpace(hi): fpace(hi + shift)})
    walk(c.get("sections") or [])
    text = c.get("courseDescription") or ""
    if race:
        p = round(old) + shift
        text = RACE_TEXT.sub(f"objectif {pb.hms(time_s)} soit {fpace(p)}/km", text)
    elif texts:
        text = re.sub(r"\d+:\d\d", lambda m: texts.get(m.group(0), m.group(0)), text)
    c["courseDescription"] = text
    return c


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


def keep(db: DB, s: Settings, changes: list[dict]) -> dict:
    """A plan followed in the app changes at once, and can be undone; one on COROS waits for the athlete to send it."""
    if not pe.is_local(service.plan_meta(db)):
        return {"pending": queue(db, changes), "applied": 0}
    if not changes:
        return {"pending": len(screens.pending(db)), "applied": 0}
    res = asyncio.run(pe.push_changes(s, db, changes))
    db.set_meta("plan_undo", json.dumps([{**ch, "before": ch["after"], "after": ch["before"] or [pe.REST], "reason": "Annulé"}
                                         for ch in changes if ch["date"] in res["applied"]]))
    return {"pending": len(screens.pending(db)), "applied": len(res["applied"])}


def undo(db: DB, s: Settings) -> dict:
    """Takes back the last change of a plan followed in the app."""
    last = json.loads(db.get_meta("plan_undo") or "[]")
    if not last:
        raise pe.PlanError("Il n'y a rien à annuler.")
    db.set_meta("plan_undo", "[]")
    return {"applied": len(asyncio.run(pe.push_changes(s, db, last))["applied"])}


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
    """The catalogue with this athlete's paces, each session's intensity in % of VMA, and where the VMA comes from. A
    VMA typed here (a ramp test, a guess) only changes this screen: the plans keep the training VMA."""
    c = context(db, s)
    info, trained = c["vma_info"], c["vma"]
    if vma_kmh:
        if not 6 <= vma_kmh <= 26:
            raise pe.PlanError("VMA entre 6 et 26 km/h.")
        c["vma"] = vma_kmh / 3.6
    items = []
    for w in wk.CATALOG:
        sm = wk.summary(w, c["vma"], c["threshold"], c["goal_pace"], c["paces"]["easy"], walk)
        pct = wk.vma_pct(w, c["vma"], c["threshold"], c["goal_pace"], c["paces"]["easy"])
        items.append({"key": w.key, "category": w.category, "name": wk.name_of(w, c["race"]), "objective": w.objective, "intensity": w.intensity,
                      "editable": not w.ladder and w.category != "Reprise", "fast": sm["pace"][0], "slow": sm["pace"][1], "pct": pct,
                      "per_rep": sm["per_rep"], "recovery": sm["rec"], "km": sm["total_m"] / 1000, "work_km": sm["work_m"] / 1000, "time_s": sm["total_s"],
                      "work_s": sm["work_s"], "reps": w.reps * w.sets,
                      "params": {"reps": w.reps, "unit": w.unit, "value": w.value, "lo": w.lo, "hi": w.hi, "rec": w.rec, "rec_unit": w.rec_unit,
                                 "sets": w.sets, "set_rec_s": w.set_rec_s}})
    waiting, last = screens.pending(db), (date.today() + timedelta(days=60)).isoformat()
    peak = info.get("peak")
    return {"categories": wk.CATEGORIES, "items": items, "vma_kmh": c["vma"] * 3.6, "goal_pace": c["goal_pace"], "race": c["race"],
            "levels": wk.LEVELS, "training_kmh": trained * 3.6, "typed": bool(vma_kmh), "source": service.VMA_SOURCES.get(info.get("source"), ""),
            "ramp_kmh": peak["vma"] * 3.6 if peak else None, "threshold_pct": 1000 / c["threshold"] / c["vma"] * 100,
            "days": [{"date": d["date"], "what": " + ".join(x["courseName"] for x in screens.effective(d, waiting) if x.get("sportType") != 4)}
                     for d in _open_rows(db, date.today().isoformat()) if d["date"] <= last]}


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
    # without a time aimed at, the plan is written for what the athlete can run today
    level = service.estimate_over(db, s, dist, num("ascent_m", 0.0))["estimate"] if program in pb.RACES else None
    return pb.Params(name=name[:80], goal=goal[:60], program=program, race_date=end, weeks=int(num("weeks", 10)), distance_m=dist,
                     ascent_m=num("ascent_m", 0.0), run_days=sorted({int(x) for x in prm.get("run_days") or [1, 3, 6]}), quality=int(num("quality", 2)),
                     sessions_start=int(num("sessions_start", 0)), sessions_end=int(num("sessions_end", 0)), any_days=bool(prm.get("any_days")),
                     start_km=start_km, peak_km=max(start_km, num("peak_km", start_km)) if program in ("maintien", "reprise") else num("peak_km", start_km * 1.4),
                     vma=vma, threshold_pace=c["threshold"], goal_time=num("goal_time") or level, long_day=int(num("long_day", 6)))


def draft_view(db: DB, s: Settings, plan: dict, vma: float | None = None) -> dict:
    """A plan week by week, for the generator's preview and for a saved draft (`vma`: the one it is written for)."""
    a = service.athlete(db, s)
    start, weeks = date.fromisoformat(plan["start"]), []
    for i in range(plan["weeks"]):
        ws = start + timedelta(weeks=i)
        days = [(ws + timedelta(days=k)).isoformat() for k in range(7)]
        phase = next((p["name"] for p in plan["phases"] if p["start"] <= ws.isoformat() <= p["end"]), "")
        cells = [{"date": d, "courses": screens._courses(plan["days"].get(d, []), a, vma)} for d in days]
        weeks.append({"start": ws.isoformat(), "phase": phase, "days": cells, "km": sum(c["km"] for x in cells for c in x["courses"])})
    return {"start": plan["start"], "weeks": weeks, "phases": plan["phases"], "overview": plan["overview"], "templates": pe.TEMPLATES}


def generator_defaults(db: DB, s: Settings) -> dict:
    """Starting values drawn from what the athlete has been doing, not from a typical runner."""
    from coach import profile as pf
    p, c, today = pf.load(db), context(db, s), date.today()
    monday = today - timedelta(days=today.weekday())
    acts = db.activities((monday - timedelta(weeks=6)).isoformat(), (monday - timedelta(days=1)).isoformat())
    km = sorted(sum(a["distance_km"] or 0 for a in acts if (monday - timedelta(weeks=i + 1)).isoformat() <= a["date"] < (monday - timedelta(weeks=i)).isoformat())
                for i in range(6))
    last = sum(sum(a["distance_km"] or 0 for a in acts if (monday - timedelta(weeks=i + 1)).isoformat() <= a["date"] < (monday - timedelta(weeks=i)).isoformat())
               for i in range(2)) / 2
    usual = max((km[2] + km[3]) / 2, last)  # back from a break, the last two weeks say more than the empty ones before
    g = c["goal"]
    start_km = max(8, round(usual)) if usual else 15
    runs = sorted(sum(1 for a in acts if (monday - timedelta(weeks=i + 1)).isoformat() <= a["date"] < (monday - timedelta(weeks=i)).isoformat())
                  for i in range(4))
    days = max(2, min(7, round((runs[1] + runs[2]) / 2))) if any(runs) else len(p.run_days)
    weeks = 10 if not g else max(4, min(30, (g.day - monday).days // 7 + 1))
    end = g.day if g else monday + timedelta(weeks=10, days=6)
    race = bool(g and g.is_race)
    end_n = min(7, days + (1 if weeks >= 8 and race else 0) + (1 if weeks >= 12 and race and (g.distance_m or 0) > 15000 else 0))
    return {"programs": pb.PROGRAMS, "weekdays": pb.WEEKDAYS, "program": g.kind if g else "foncier", "date": end.isoformat(), "weeks": min(weeks, 16),
            "distance_m": g.distance_m if g else p.ref_distance_m, "ascent_m": g.ascent_m if g else 0, "goal": g.label if g else "",
            "goal_time": g.target_s if g else None, "run_days": p.run_days, "long_day": p.long_day, "any_days": p.any_days,
            "sessions_start": days, "sessions_end": end_n, "usual_sessions": (runs[1] + runs[2]) / 2 if any(runs) else None,
            "quality": 1 if days <= 3 else 2, "start_km": start_km, "peak_km": peak_km(start_km, min(weeks, 16), end_n), "vma_kmh": round(c["vma"] * 3.6, 1),
            "usual_km": usual}


def peak_km(start_km: float, weeks: int, sessions: int) -> int:
    """Volume at the peak: what the weeks allow (about +4.5 % a week, +70 % at most), and enough for the runs asked
    (9 km a run on average) without going past it."""
    return round(min(start_km * min(1.7, 1 + 0.045 * weeks), max(start_km * 1.2, 9 * sessions)))
