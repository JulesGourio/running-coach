"""What the app does besides showing screens: shared by the web API (coach.api) and the Android app (coach.mobile)."""
from __future__ import annotations

import asyncio
from datetime import date
from typing import Any, Callable

from coach import free
from coach import goals as gl
from coach import profile as pf
from coach import plan_builder as pb
from coach import plan_edit as pe
from coach import plan_ops, report, screens, service
from coach.config import Settings
from coach.db import DB
from coach.metrics import progress as prog

Log = Callable[[str], None]


class Unknown(LookupError):
    """The session or draft asked for doesn't exist."""


def day_of(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


# ---- sessions, tests ----------------------------------------------------------------------------------------

def save_verdict(db: DB, label_id: str, text: str, score: float | None = None) -> None:
    if not db.activity(label_id):
        raise Unknown("Séance inconnue.")
    if score is not None and not 0 <= score <= 10:
        raise ValueError("Note entre 0 et 10.")
    db.save_verdict(label_id, text.strip()[:5000], score)


def week_report(db: DB, s: Settings, week: str | None = None) -> dict:
    rep = report.regenerate(db, s, day_of(week)) if week else report.ensure_last_week(db, s)
    return {**rep, "weeks": sorted(report.reports(db), reverse=True)}


def add_vma_test(db: DB, kind: str, day: str, distance_m: float | None = None, time_s: float | None = None, kmh: float | None = None) -> dict:
    if kind not in prog.TEST_KINDS:
        raise ValueError("Type de test inconnu.")
    if date.fromisoformat(day) > date.today():
        raise ValueError("La date du test est à venir.")
    if (kind == "6min" and not distance_m) or (kind == "effort" and not (distance_m and time_s)) or (kind == "manuel" and not kmh):
        raise ValueError("Complète le résultat du test.")
    v = prog.vma_from_test(kind, distance_m=distance_m, time_s=time_s, kmh=kmh)
    if not 6 <= v * 3.6 <= 27:
        raise ValueError(f"Résultat improbable ({v * 3.6:.1f} km/h) : vérifie la distance et le temps.".replace(".", ",", 1))
    detail = {"6min": f"test 6 min, {distance_m or 0:.0f} m", "effort": f"{distance_m or 0:.0f} m en {pb.hms(time_s or 0)}",
              "manuel": f"VMA saisie {kmh or 0:.1f} km/h".replace(".", ",")}[kind]
    service.add_vma_test(db, day, kind, v, detail)
    return {"vma_kmh": v * 3.6}


# ---- plan ---------------------------------------------------------------------------------------------------

def _names(courses: list[dict]) -> str:
    return " + ".join(c["courseName"] for c in courses if c.get("sportType") != 4) or "Repos"


def plan_editor(db: DB, s: Settings, day: str) -> dict:
    """What the editor of a day starts from: its current sessions, the templates with their paces, the days to swap with."""
    waiting, x = screens.pending(db), plan_ops.context(db, s)
    row = plan_ops.day_row(db, day)
    d0 = date.fromisoformat(day)
    ran = {a["date"] for a in db.activities(date.today().isoformat())}
    near = [r for r in db.plan_days(date.today().isoformat()) if abs((date.fromisoformat(r["date"]) - d0).days) <= 10 and r["date"] != day
            and not pe.day_is_done(r) and r["date"] not in ran]
    return {"date": day, "courses": screens._courses(screens.effective(row, waiting), x["a"], x["vma"]), "templates": pe.TEMPLATES,
            "paces": x["paces"], "swaps": [{"date": r["date"], "free": not screens.effective(r, waiting), "what": _names(screens.effective(r, waiting))} for r in near]}


def plan_change(db: DB, s: Settings, day: str, op: dict, keep: bool = False) -> dict:
    """Preview of an operation on a day; with `keep`, it joins the changes waiting to be sent."""
    changes = plan_ops.operation(db, s, day, op)
    a = service.athlete(db, s)
    return {"changes": [{"date": ch["date"], "after": screens._courses(ch["after"], a, screens.vma_now(db, s))} for ch in changes],
            **(plan_ops.keep(db, s, changes) if keep else {"pending": len(screens.pending(db))})}


def plan_bulk(db: DB, s: Settings, week: str, scope: str = "week", only_quality: bool = False, volume_pct: float = 100,
              shift_s: int = 0, keep: bool = False) -> dict:
    if scope not in ("week", "rest"):
        raise ValueError("Période inconnue.")
    changes = plan_ops.bulk(db, s, scope, screens._monday(date.fromisoformat(week)), only_quality, volume_pct, shift_s)
    return {"days": len(changes), **(plan_ops.keep(db, s, changes) if keep else {"pending": len(screens.pending(db))})}


def _sample(changes: list[dict]) -> list[dict]:
    return [{"date": ch["date"], "before": _names(ch["before"]), "after": _names(ch["after"]), "detail": " + ".join(pe.course_text(c) for c in ch["after"])} for ch in changes[:6]]


def plan_days(db: DB, s: Settings, run_days: list[int], long_day: int, keep: bool = False, sessions: int | None = None,
              sessions_end: int | None = None, any_days: bool = False) -> dict:
    """The rest of the plan with other runs a week or on other weekdays; the profile follows, so the next plan starts
    from them."""
    changes = plan_ops.change_days(db, s, run_days, long_day, sessions, sessions_end, any_days)
    if keep:
        pf.update(db, {"long_day": long_day, "any_days": any_days, **({} if any_days else {"run_days": sorted(set(run_days))})})
    return {"days": len(changes), "sample": _sample(changes), **(plan_ops.keep(db, s, changes) if keep else {})}


def plan_target(db: DB, s: Settings, time_s: float, keep: bool = False) -> dict:
    """The sessions at race pace, and the race, for another time."""
    race = plan_ops.race_in_plan(db)
    changes = plan_ops.retarget(db, s, time_s)
    return {"days": len(changes), "sample": _sample(changes), "from_s": race["time_s"], **(plan_ops.keep(db, s, changes) if keep else {})}


def plan_suggestion(db: DB, s: Settings, title: str) -> dict:
    sg = next((x for x in pe.suggestions(db, s) if x["title"] == title), None)
    if not sg:
        raise pe.PlanError("Cette suggestion n'est plus d'actualité.")
    return plan_ops.keep(db, s, sg["changes"])


def _draft(db: DB, draft_id: str) -> dict:
    d = next((x for x in pb.drafts(db) if x["id"] == draft_id), None)
    if not d:
        raise Unknown("Brouillon inconnu.")
    return d


def draft_preview(db: DB, s: Settings, params: dict, keep: bool = False) -> dict:
    p = plan_ops.draft_params(db, s, params)
    plan = pb.build(p)
    aim, cur = params.get("goal_time") or None, gl.race(db, s)
    if keep and cur and aim and cur.date == p.race_date.isoformat() and abs(cur.distance_m - p.distance_m) < 500 and cur.target_s != aim:
        gl.save_goal(db, {**cur.__dict__, "target_s": aim}, s)  # one time for a race, wherever it is written
    if keep:  # the next plan, and "Mes séances", start from these choices
        pf.update(db, {"long_day": p.long_day, "any_days": p.any_days, **({} if p.any_days else {"run_days": p.run_days})})
    if keep and p.program in gl.RACES and not cur:  # no need to write the same race twice
        gl.save_goal(db, {"kind": p.program, "label": p.goal, "date": p.race_date.isoformat(), "distance_m": p.distance_m,
                          "ascent_m": p.ascent_m, "target_s": params.get("goal_time") or None, "primary": True}, s)
    return {**plan_ops.draft_view(db, s, plan, p.vma), "name": p.name, "id": pb.save_draft(db, p, plan) if keep else None}


def draft(db: DB, s: Settings, draft_id: str) -> dict:
    d = _draft(db, draft_id)
    view = plan_ops.draft_view(db, s, d["plan"], d["params"].get("vma"))
    return {**view, **screens.draft_row(d), "weeks": view["weeks"]}


def draft_day(db: DB, s: Settings, draft_id: str, day: str, op: dict, keep: bool = True) -> dict:
    d, x = _draft(db, draft_id), plan_ops.context(db, s)
    prm = d["params"]
    x |= {"vma": prm["vma"], "threshold": prm["threshold_pace"]}
    x["paces"] = {**x["paces"], "easy": pb.easy_pace(prm["vma"])}
    days, start = d["plan"]["days"], date.fromisoformat(d["plan"]["start"])
    for q in [day, *([op["with"]] if op.get("type") == "swap" and op.get("with") else [])]:
        if not 0 <= (date.fromisoformat(q) - start).days < 7 * d["plan"]["weeks"]:
            raise pe.PlanError("Ce jour est en dehors du plan.")
    after, _ = plan_ops.edit({q: days.get(q, []) for q in {day, op.get("with") or day}}, day, op, x)
    if errs := [e for cs in after.values() for c in cs for e in pe.validate(c)]:
        raise pe.PlanError(" ; ".join(errs[:5]))
    if keep:
        for q, cs in after.items():
            pb.set_draft_day(db, draft_id, q, [c for c in cs if c.get("sportType") != 4])
    return {"changes": [{"date": q, "after": screens._courses(cs, x["a"], x["vma"])} for q, cs in after.items()]}


def draft_delete(db: DB, draft_id: str) -> None:
    _draft(db, draft_id)
    pb.delete_draft(db, draft_id)


def draft_start(db: DB, s: Settings, draft_id: str, where: str) -> Any:
    """Follow a draft in the app, or create it on COROS (once per plan)."""
    _draft(db, draft_id)
    if where == "app":
        return pb.activate_local(db, draft_id)
    return asyncio.run(pb.create_in_coros(s, db, draft_id))


# ---- COROS --------------------------------------------------------------------------------------------------

def sync(db: DB, s: Settings, days: int = 21, log: Log = print) -> int:
    """What is new on COROS since the last time. The first time, also everything older: recent sessions first, so the
    app is usable at once. Returns the number of sessions analysed."""
    from coach.sync import analyze, sync_history, sync_mcp
    if last := db.get_meta("last_sync"):
        days = max(days, (date.today() - date.fromisoformat(last[:10])).days + 3)
    log("Lecture des séances récentes…")
    asyncio.run(sync_mcp(s, db, days=days, interactive=False, log=log))
    n = analyze(s, db, log=log)
    if not db.get_meta("history_since"):
        log("Première fois : chargement de toutes tes séances passées…")
        asyncio.run(sync_history(s, db, days=5000, log=log))
        log("Détail des séances des derniers mois…")  # older ones follow, 15 at each sync: COROS gives 50 files a day
        asyncio.run(sync_mcp(s, db, days=days, max_fit=30, interactive=False, log=log))
        n += analyze(s, db, log=log)
    return n


def reread_plan(db: DB, s: Settings) -> None:
    from coach.sources import coros
    from coach.sync import refresh_plan

    async def run():
        async with coros.client(s) as x:
            await refresh_plan(x, db)
    asyncio.run(run())


def delete_goal(db: DB, s: Settings, goal_id: str) -> None:
    gl.delete_goal(db, goal_id, s)


# ---- sessions outside the plan ------------------------------------------------------------------------------

def _free_row(x: dict, a, vma) -> dict:
    return {"id": x["id"], "date": x["date"], "source": x.get("source") or {}, "sent": x.get("sent") or [],
            "course": screens._courses([x["course"]], a, vma)[0]}


def free_list(db: DB, s: Settings) -> dict:
    a, vma = service.athlete(db, s), screens.vma_now(db, s)
    return {"items": [_free_row(x, a, vma) for x in free.upcoming(db, 120)], "coros": coros_connected(s), "coros_days": free.COROS_DAYS,
            "sent": free.sent(db)[-20:]}


def coros_connected(s: Settings) -> bool:
    from coach.sources import coros
    return coros.connected(s)


def free_course(db: DB, s: Settings, params: dict) -> dict:
    return plan_ops.workout(params or {}, plan_ops.context(db, s))


def free_preview(db: DB, s: Settings, params: dict) -> dict:
    c = free_course(db, s, params)
    return {"course": screens._courses([c], service.athlete(db, s), screens.vma_now(db, s))[0]}


def free_add(db: DB, s: Settings, day: str, params: dict) -> dict:
    x = free.add(db, day, free_course(db, s, params), {k: v for k, v in (params or {}).items() if k != "vma_kmh"})
    return _free_row(x, service.athlete(db, s), screens.vma_now(db, s))


def free_update(db: DB, s: Settings, sid: str, day: str | None = None, params: dict | None = None) -> dict:
    course = free_course(db, s, params) if params else None
    x = free.update(db, sid, day, course, params)
    return _free_row(x, service.athlete(db, s), screens.vma_now(db, s))


def free_coros(db: DB, s: Settings, where: str, day: str | None = None, params: dict | None = None, sid: str | None = None,
               keep: bool = False, client=None) -> dict:
    """What goes to COROS (`keep` False: only checked, nothing is sent), then sends it once."""
    course = free.get(db, sid)["course"] if sid else free_course(db, s, params or {})
    job = free.prepare(db, course, where, day)
    if not keep:
        return {"name": job["args"]["course"]["courseName"], "date": day if where == "date" else None, "where": free.WHERE[where]}
    msg = asyncio.run(free.send(s, db, course, where, day, sid, client))
    return {"message": msg}


def plan_count(db: DB, s: Settings, ref: str, what: str, value: Any = None) -> tuple[dict, tuple[str, str]]:
    """Whether a plan counts: `what` is "follow" (True, False or None for the app to decide), "abandon" (from the day
    `value`, today by default) or "resume". Returns the plan and the days whose runs are to be judged again."""
    from coach import plans
    if what == "follow":
        if value not in (True, False, None):
            raise pe.PlanError("Choix inconnu.")
        p = plans.set_follow(db, ref, value)
    elif what == "abandon":
        p = plans.abandon(db, ref, value)
    elif what == "resume":
        p = plans.resume(db, ref)
    else:
        raise pe.PlanError("Action inconnue.")
    report.forget_last_week(db)
    return next(x for x in plans.view(db) if x["ref"] == ref), (p["start"], p["end"])
