"""Local web app: the JSON API used by the interface in web/, and the interface itself. It only listens on this
computer; requests from another site are refused (see `guard`)."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from coach import athletes, jobs, plan_ops, report, screens, service
from coach import goals as gl
from coach import plan_builder as pb
from coach import plan_edit as pe
from coach import profile as pf
from coach.config import ROOT, Settings
from coach.db import DB
from coach.jsonable import jsonable
from coach.metrics import progress as prog

WEB = next((p for p in (ROOT / "web", Path(__file__).parent / "web") if p.exists()), ROOT / "web")  # sources, or installed package
MAX_UPLOAD = 300 * 2**20
app = FastAPI(title="Running Coach", version="1.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)

Ctx = tuple[Settings, DB]


def allowed_hosts() -> set[str]:
    return {"localhost", "127.0.0.1", "[::1]", "testserver", *filter(None, os.getenv("COACH_HOSTS", "").split(","))}


@app.middleware("http")
async def guard(request: Request, call_next):
    """Two locks for a server without accounts: the host name must be local (a page elsewhere can't reach it through
    DNS), and a write needs a header that another site can't send without our permission."""
    host = request.headers.get("host", "")
    host = host.rsplit(":", 1)[0] if not host.endswith("]") else host
    if host not in allowed_hosts():
        return JSONResponse({"detail": "Hôte refusé."}, 403)
    if request.method not in ("GET", "HEAD") and request.headers.get("x-coach") != "1":
        return JSONResponse({"detail": "Requête refusée."}, 403)
    response = await call_next(request)
    if not request.url.path.startswith("/api/docs"):
        response.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
                                                       "style-src 'self' 'unsafe-inline'; frame-ancestors 'none'")
    response.headers["X-Content-Type-Options"] = "nosniff"
    if not request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-cache"
    return response


def ctx(x_athlete: str | None = Header(None)) -> Ctx:
    return athletes.open_athlete(x_athlete)


C = Depends(ctx)


@app.exception_handler(athletes.UnknownAthlete)
async def _unknown(_: Request, e: athletes.UnknownAthlete):
    return JSONResponse({"detail": e.args[0], "code": "athlete"}, 404)


@app.exception_handler(pe.PlanError)
@app.exception_handler(jobs.Busy)
@app.exception_handler(ValueError)
async def _refused(_: Request, e: Exception):
    """PlanError, ProfileError, GoalError, Busy: the message is written for the athlete. A bare ValueError may also be
    a bug: keep its trace in the terminal."""
    if type(e) is ValueError:
        logging.getLogger("uvicorn.error").warning("Requête refusée", exc_info=e)
    return JSONResponse({"detail": str(e)}, 400)


def _day(text: str | None) -> date | None:
    return date.fromisoformat(text) if text else None


# ---- screens ------------------------------------------------------------------------------------------------

@app.get("/api/state")
def get_state(c: Ctx = C):
    return jsonable(screens.state(c[1], c[0]))


@app.get("/api/today")
def get_today(c: Ctx = C):
    return jsonable(screens.today(c[1], c[0]))


@app.get("/api/activities")
def get_activities(c: Ctx = C, days: int = Query(91, ge=1, le=20000), sport: str = Query("run", pattern="^(run|other|all)$")):
    return jsonable(screens.activities(c[1], c[0], days, sport))


@app.get("/api/activities/{label_id}")
def get_activity(label_id: str, c: Ctx = C):
    d = screens.activity(c[1], c[0], label_id)
    if not d:
        raise HTTPException(404, "Séance inconnue.")
    return jsonable(d)


@app.put("/api/activities/{label_id}/verdict")
def put_verdict(label_id: str, c: Ctx = C, text: str = Body(..., max_length=5000), score: float | None = Body(None, ge=0, le=10)):
    if not c[1].activity(label_id):
        raise HTTPException(404, "Séance inconnue.")
    c[1].save_verdict(label_id, text.strip(), score)
    return {"ok": True}


@app.get("/api/form")
def get_form(c: Ctx = C, days: int = Query(90, ge=14, le=1100)):
    return jsonable(screens.form(c[1], c[0], days))


@app.get("/api/recovery")
def get_recovery(c: Ctx = C, days: int = Query(60, ge=14, le=1100)):
    return jsonable(screens.recovery(c[1], c[0], days))


@app.get("/api/sleep")
def get_sleep(c: Ctx = C, days: int = Query(90, ge=7, le=1100)):
    return jsonable(screens.sleep(c[1], c[0], days))


@app.get("/api/progress")
def get_progress(c: Ctx = C):
    return jsonable(screens.progress(c[1], c[0]))


@app.get("/api/volume")
def get_volume(c: Ctx = C, period: str = "1a", sport: str = Query("run", pattern="^(run|all)$")):
    return jsonable(screens.volume(c[1], c[0], period, sport))


@app.get("/api/report")
def get_report(c: Ctx = C, week: str | None = None):
    s, db = c
    rep = report.regenerate(db, s, _day(week)) if week else report.ensure_last_week(db, s)
    return jsonable({**rep, "weeks": sorted(report.reports(db), reverse=True)})


# ---- profile, goals, athletes --------------------------------------------------------------------------------

@app.get("/api/settings")
def get_settings_(c: Ctx = C):
    return jsonable(screens.settings(c[1], c[0]))


@app.put("/api/profile")
def put_profile(changes: dict = Body(...), c: Ctx = C):
    """Saves, then analyses again what depends on the profile (zones, load) in the background."""
    from coach.sync import analyze
    s, db = c
    pf.update(db, changes)
    job = None
    if db.analyses():
        try:
            job = jobs.start(s.athlete, "Recalcul des analyses", lambda log: analyze(s, db, log=log))["id"]
        except jobs.Busy:  # a sync is running: it ends with the same analysis, on the new profile
            pass
    return {"ok": True, "job": job}


@app.post("/api/goals")
def post_goal(data: dict = Body(...), c: Ctx = C):
    return jsonable(gl.save_goal(c[1], data, c[0]).__dict__)


@app.delete("/api/goals/{goal_id}")
def del_goal(goal_id: str, c: Ctx = C):
    gl.delete_goal(c[1], goal_id, c[0])
    return {"ok": True}


@app.post("/api/athletes")
def post_athlete(name: str = Body(..., embed=True, max_length=60)):
    return {"slug": athletes.create(name)}


@app.post("/api/vma-tests")
def post_test(c: Ctx = C, kind: str = Body(...), day: str = Body(...), distance_m: float | None = Body(None), time_s: float | None = Body(None),
              kmh: float | None = Body(None)):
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
    service.add_vma_test(c[1], day, kind, v, detail)
    return {"vma_kmh": v * 3.6}


@app.delete("/api/vma-tests/{day}")
def del_test(day: str, c: Ctx = C):
    service.delete_vma_test(c[1], day)
    return {"ok": True}


# ---- plan ---------------------------------------------------------------------------------------------------

@app.get("/api/plan")
def get_plan(c: Ctx = C, week: str | None = None):
    d = _day(week)
    return jsonable(screens.plan(c[1], c[0], screens._monday(d) if d else None))


@app.get("/api/plan/editor")
def get_editor(day: str, c: Ctx = C):
    """What the editor of a day starts from: its current sessions, the templates with their paces, the days to swap with."""
    s, db = c
    waiting, x = screens.pending(db), plan_ops.context(db, s)
    row = plan_ops.day_row(db, day)
    d0 = date.fromisoformat(day)
    ran = {a["date"] for a in db.activities(date.today().isoformat())}
    near = [r for r in db.plan_days(date.today().isoformat()) if abs((date.fromisoformat(r["date"]) - d0).days) <= 10 and r["date"] != day
            and not pe.day_is_done(r) and r["date"] not in ran]
    return jsonable({"date": day, "courses": screens._courses(screens.effective(row, waiting), x["a"]), "templates": pe.TEMPLATES,
                     "paces": x["paces"], "swaps": [{"date": r["date"], "what": pe.describe(screens.effective(r, waiting))} for r in near]})


@app.post("/api/plan/change")
def post_change(c: Ctx = C, day: str = Body(...), op: dict = Body(...), keep: bool = Body(False)):
    """Preview of an operation on a day; with `keep`, it joins the changes waiting to be sent."""
    s, db = c
    changes = plan_ops.operation(db, s, day, op)
    a = service.athlete(db, s)
    return jsonable({"changes": [{"date": ch["date"], "after": screens._courses(ch["after"], a)} for ch in changes],
                     "pending": plan_ops.queue(db, changes) if keep else len(screens.pending(db))})


@app.post("/api/plan/bulk")
def post_bulk(c: Ctx = C, scope: str = Body("week", pattern="^(week|rest)$"), week: str = Body(...), only_quality: bool = Body(False),
              volume_pct: float = Body(100), shift_s: int = Body(0), keep: bool = Body(False)):
    s, db = c
    changes = plan_ops.bulk(db, s, scope, screens._monday(_day(week)), only_quality, volume_pct, shift_s)
    return {"days": len(changes), "pending": plan_ops.queue(db, changes) if keep else len(screens.pending(db))}


@app.post("/api/plan/suggestion")
def post_suggestion(title: str = Body(..., embed=True), c: Ctx = C):
    s, db = c
    sg = next((x for x in pe.suggestions(db, s) if x["title"] == title), None)
    if not sg:
        raise pe.PlanError("Cette suggestion n'est plus d'actualité.")
    return {"pending": plan_ops.queue(db, sg["changes"])}


@app.delete("/api/plan/pending")
def del_pending(c: Ctx = C, day: str | None = None):
    return {"pending": plan_ops.unqueue(c[1], day)}


@app.post("/api/plan/push")
def post_push(c: Ctx = C):
    """Writes the waiting changes: on COROS, or here for a plan followed in the app."""
    s, db = c
    return {"job": jobs.start(s.athlete, "Envoi du plan", lambda log: asyncio.run(plan_ops.push(db, s)))["id"]}


@app.post("/api/plan/leave")
def post_leave(c: Ctx = C):
    pb.leave_local(c[1])
    return {"ok": True}


@app.get("/api/generator")
def get_generator(c: Ctx = C):
    return jsonable(plan_ops.generator_defaults(c[1], c[0]))


@app.post("/api/drafts")
def post_draft(c: Ctx = C, params: dict = Body(...), keep: bool = Body(False)):
    s, db = c
    p = plan_ops.draft_params(db, s, params)
    plan = pb.build(p)
    return jsonable({**plan_ops.draft_view(db, s, plan), "name": p.name, "id": pb.save_draft(db, p, plan) if keep else None})


def _draft(db: DB, draft_id: str) -> dict:
    d = next((x for x in pb.drafts(db) if x["id"] == draft_id), None)
    if not d:
        raise HTTPException(404, "Brouillon inconnu.")
    return d


@app.get("/api/drafts/{draft_id}")
def get_draft(draft_id: str, c: Ctx = C):
    d = _draft(c[1], draft_id)
    return jsonable({**plan_ops.draft_view(c[1], c[0], d["plan"]), **screens.draft_row(d), "weeks": plan_ops.draft_view(c[1], c[0], d["plan"])["weeks"]})


@app.put("/api/drafts/{draft_id}/days/{day}")
def put_draft_day(draft_id: str, day: str, c: Ctx = C, op: dict = Body(..., embed=True)):
    s, db = c
    d, x = _draft(db, draft_id), plan_ops.context(db, s)
    prm = d["params"]
    x |= {"vma": prm["vma"], "threshold": prm["threshold_pace"]}
    x["paces"] = {**x["paces"], "easy": pb.easy_pace(prm["vma"])}
    _day(day)
    new = plan_ops.workout(op.get("params") or {}, x) if op.get("type") == "workout" else plan_ops.template(op.get("template", ""), op.get("params") or {}, x)
    pb.set_draft_day(db, draft_id, day, [] if new.get("sportType") == 4 else [new])
    return {"ok": True}


@app.delete("/api/drafts/{draft_id}")
def del_draft(draft_id: str, c: Ctx = C):
    _draft(c[1], draft_id)
    pb.delete_draft(c[1], draft_id)
    return {"ok": True}


@app.post("/api/drafts/{draft_id}/start")
def start_draft(draft_id: str, c: Ctx = C, where: str = Body(..., embed=True, pattern="^(app|coros)$")):
    s, db = c
    _draft(db, draft_id)
    if where == "app":
        pb.activate_local(db, draft_id)
        return {"job": None}
    return {"job": jobs.start(s.athlete, "Création du plan dans COROS", lambda log: asyncio.run(pb.create_in_coros(s, db, draft_id)))["id"]}


@app.get("/api/library")
def get_library(c: Ctx = C, vma: float | None = None, walk: bool = False):
    return jsonable(plan_ops.library(c[1], c[0], vma, walk))


# ---- race day -----------------------------------------------------------------------------------------------

@app.post("/api/race")
def post_race(c: Ctx = C, prm: dict = Body(...)):
    from coach import raceday
    return jsonable(raceday.compute(c[1], c[0], prm))


@app.post("/api/race/queue")
def post_race_queue(c: Ctx = C, prm: dict = Body(...)):
    from coach import raceday
    return {"pending": raceday.queue(c[1], c[0], prm)}


# ---- data ---------------------------------------------------------------------------------------------------

@app.post("/api/import")
async def post_import(request: Request, name: str = Query(..., max_length=300), c: Ctx = C):
    """One FIT file (or .fit.gz, .zip) as the request body."""
    from coach.sources.fit_folder import import_upload
    s, db = c
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_UPLOAD:
            raise HTTPException(413, "Fichier trop volumineux (300 Mo au plus).")
    return jsonable(await asyncio.to_thread(import_upload, Path(name).name, bytes(data), db, s.fit_dir))


def _sync(s: Settings, db: DB, days: int, log) -> Any:
    from coach.sync import analyze, sync_mcp
    asyncio.run(sync_mcp(s, db, days=days, interactive=False, log=log))
    return analyze(s, db, log=log)


@app.post("/api/jobs/{kind}")
def post_job(kind: str, c: Ctx = C, days: int = Query(21, ge=1, le=5000)):
    from coach.sync import analyze, refresh_plan, sync_history
    s, db = c

    async def plan_only():
        from coach.sources.coros_mcp import CorosMCP
        async with CorosMCP(s) as x:
            await refresh_plan(x, db)

    async def login():
        from coach.sources.coros_mcp import CorosMCP
        async with CorosMCP(s, interactive=True) as x:
            return len(await x.tool_names())
    work = {
        "sync": ("Synchronisation COROS", lambda log: _sync(s, db, days, log)),
        "history": ("Historique COROS", lambda log: asyncio.run(sync_history(s, db, days=days, log=log))),
        "plan": ("Lecture du plan COROS", lambda log: asyncio.run(plan_only())),
        "login": ("Connexion à COROS", lambda log: asyncio.run(login())),
        "analyze": ("Analyse des séances", lambda log: analyze(s, db, log=log)),
    }.get(kind)
    if not work:
        raise HTTPException(404, "Opération inconnue.")
    return {"job": jobs.start(s.athlete, *work)["id"]}


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, c: Ctx = C):
    j = jobs.get(c[0].athlete, job_id)
    if not j:
        raise HTTPException(404, "Opération inconnue.")
    return jsonable({k: v for k, v in j.items() if k != "athlete"})


@app.get("/api/{rest:path}")
def no_route(rest: str):
    raise HTTPException(404, "Adresse inconnue.")


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


app.mount("/", StaticFiles(directory=WEB, check_dir=False), name="web")
