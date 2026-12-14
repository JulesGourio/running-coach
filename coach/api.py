"""Local web app: the JSON API used by the interface in web/, and the interface itself. It only listens on this
computer; requests from another site are refused (see `guard`)."""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import date
from pathlib import Path

from fastapi import Body, Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from coach import actions, athletes, jobs, plan_ops, screens, service
from coach import goals as gl
from coach import plan_builder as pb
from coach import plan_edit as pe
from coach import profile as pf
from coach.config import ROOT, Settings
from coach.db import DB
from coach.jsonable import jsonable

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


@app.exception_handler(actions.Unknown)
async def _missing(_: Request, e: actions.Unknown):
    return JSONResponse({"detail": e.args[0]}, 404)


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
    actions.save_verdict(c[1], label_id, text, score)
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
    return jsonable(actions.week_report(c[1], c[0], week))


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


@app.get("/api/goals")
def get_goals(c: Ctx = C):
    return jsonable(screens.objective(c[1], c[0]))


@app.get("/api/estimate")
def get_estimate(c: Ctx = C, distance_m: float = Query(ge=400, le=400000), ascent_m: float = Query(0, ge=0, le=30000), day: date | None = None):
    return jsonable(screens.estimate(c[1], c[0], distance_m, ascent_m, day.isoformat() if day else None))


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
    return actions.add_vma_test(c[1], kind, day, distance_m, time_s, kmh)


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
    return jsonable(actions.plan_editor(c[1], c[0], day))


@app.post("/api/plan/change")
def post_change(c: Ctx = C, day: str = Body(...), op: dict = Body(...), keep: bool = Body(False)):
    return jsonable(actions.plan_change(c[1], c[0], day, op, keep))


@app.post("/api/plan/bulk")
def post_bulk(c: Ctx = C, scope: str = Body("week", pattern="^(week|rest)$"), week: str = Body(...), only_quality: bool = Body(False),
              volume_pct: float = Body(100), shift_s: int = Body(0), keep: bool = Body(False)):
    return actions.plan_bulk(c[1], c[0], week, scope, only_quality, volume_pct, shift_s, keep)


@app.post("/api/plan/days")
def post_days(c: Ctx = C, run_days: list[int] = Body([]), long_day: int = Body(6, ge=0, le=6), keep: bool = Body(False),
              sessions: int | None = Body(None, ge=2, le=7), sessions_end: int | None = Body(None, ge=2, le=7), any_days: bool = Body(False)):
    return actions.plan_days(c[1], c[0], run_days, long_day, keep, sessions, sessions_end, any_days)


@app.post("/api/plan/target")
def post_target(c: Ctx = C, time_s: float = Body(..., ge=60, le=400000), keep: bool = Body(False)):
    return actions.plan_target(c[1], c[0], time_s, keep)


@app.post("/api/plan/undo")
def post_undo(c: Ctx = C):
    return plan_ops.undo(c[1], c[0])


@app.post("/api/plan/suggestion")
def post_suggestion(title: str = Body(..., embed=True), c: Ctx = C):
    return actions.plan_suggestion(c[1], c[0], title)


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
    return jsonable(actions.draft_preview(c[1], c[0], params, keep))


@app.get("/api/drafts/{draft_id}")
def get_draft(draft_id: str, c: Ctx = C):
    return jsonable(actions.draft(c[1], c[0], draft_id))


@app.put("/api/drafts/{draft_id}/days/{day}")
def put_draft_day(draft_id: str, day: str, c: Ctx = C, op: dict = Body(...), keep: bool = Body(True)):
    return jsonable(actions.draft_day(c[1], c[0], draft_id, day, op, keep))


@app.delete("/api/drafts/{draft_id}")
def del_draft(draft_id: str, c: Ctx = C):
    actions.draft_delete(c[1], draft_id)
    return {"ok": True}


@app.post("/api/drafts/{draft_id}/start")
def start_draft(draft_id: str, c: Ctx = C, where: str = Body(..., embed=True, pattern="^(app|coros)$")):
    s, db = c
    if where == "app":
        actions.draft_start(db, s, draft_id, where)
        return {"job": None}
    actions.draft(db, s, draft_id)  # 404 before starting anything
    return {"job": jobs.start(s.athlete, "Création du plan dans COROS", lambda log: actions.draft_start(db, s, draft_id, where))["id"]}


@app.get("/api/library")
def get_library(c: Ctx = C, vma: float | None = None, walk: bool = False):
    return jsonable(plan_ops.library(c[1], c[0], vma, walk))


# ---- sessions outside the plan ------------------------------------------------------------------------------

@app.get("/api/plans")
def get_plans(c: Ctx = C):
    from coach import plans
    return {"plans": plans.view(c[1])}


@app.post("/api/plans/{ref}")
def post_plan_count(ref: str, c: Ctx = C, what: str = Body(..., pattern="^(follow|abandon|resume)$"), value: bool | str | None = Body(None)):
    """Whether runs are compared to this plan; the runs of its days are then analysed again, in the background."""
    from coach.sync import analyze
    s, db = c
    plan, span = actions.plan_count(db, s, ref, what, value)
    try:
        job = jobs.start(s.athlete, "Recalcul des analyses", lambda log: analyze(s, db, log=log, only=span))["id"]
    except jobs.Busy:
        job = None
    return {"plan": plan, "job": job}


@app.get("/api/free")
def get_free(c: Ctx = C):
    return jsonable(actions.free_list(c[1], c[0]))


@app.post("/api/free/preview")
def post_free_preview(c: Ctx = C, params: dict = Body(..., embed=True)):
    return jsonable(actions.free_preview(c[1], c[0], params))


@app.post("/api/free")
def post_free(c: Ctx = C, day: str = Body(...), params: dict = Body(...)):
    return jsonable(actions.free_add(c[1], c[0], day, params))


@app.put("/api/free/{sid}")
def put_free(sid: str, c: Ctx = C, day: str | None = Body(None), params: dict | None = Body(None)):
    return jsonable(actions.free_update(c[1], c[0], sid, day, params))


@app.delete("/api/free/{sid}")
def del_free(sid: str, c: Ctx = C):
    from coach import free
    free.delete(c[1], sid)
    return {"ok": True}


@app.post("/api/free/coros")
def post_free_coros(c: Ctx = C, where: str = Body(..., pattern="^(date|library)$"), day: str | None = Body(None), params: dict | None = Body(None),
                    sid: str | None = Body(None), keep: bool = Body(False)):
    """Checks what would go to COROS; with `keep`, sends it (once) in the background."""
    s, db = c
    check = actions.free_coros(db, s, where, day, params, sid)
    if not keep:
        return check
    return {"job": jobs.start(s.athlete, "Envoi à COROS", lambda log: actions.free_coros(db, s, where, day, params, sid, keep=True))["id"]}


# ---- race day -----------------------------------------------------------------------------------------------

@app.post("/api/race")
def post_race(c: Ctx = C, prm: dict = Body(...)):
    from coach import raceday
    return jsonable(raceday.compute(c[1], c[0], prm))


@app.post("/api/race/queue")
def post_race_queue(c: Ctx = C, prm: dict = Body(...)):
    from coach import raceday
    return raceday.queue(c[1], c[0], prm)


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


@app.post("/api/jobs/{kind}")
def post_job(kind: str, c: Ctx = C, days: int = Query(21, ge=1, le=5000)):
    from coach.sync import analyze
    s, db = c

    async def login():
        from coach.sources.coros_mcp import CorosMCP
        async with CorosMCP(s, interactive=True) as x:
            await x.tool_names()

    def connect(log) -> int:
        asyncio.run(login())
        log("Compte connecté. Chargement de tes séances…")
        return actions.sync(db, s, days, log)
    work = {
        "sync": ("Synchronisation COROS", lambda log: actions.sync(db, s, days, log)),
        "plan": ("Lecture du plan COROS", lambda log: actions.reread_plan(db, s)),
        "login": ("Connexion à COROS", connect),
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
