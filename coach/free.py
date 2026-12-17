"""Sessions outside the plan: a workout of the catalogue put on a day of the calendar, with or without a plan. They are
kept apart from the plan days, so they outlive a change of plan. A session can also go to COROS, on a date
(createScheduledWorkout, today to 90 days ahead) or without one, into the COROS workout library (createSingleWorkout).
COROS has no tool to take one back: it is removed from the COROS app."""
from __future__ import annotations

import copy
import hashlib
import json
import secrets
from datetime import date, timedelta

from coach import plan_edit as pe
from coach.config import Settings
from coach.db import DB, now_iso

COROS_DAYS = 90  # createScheduledWorkout accepts today up to 90 days ahead
WHERE = {"date": "programmée sur COROS", "library": "dans ta bibliothèque COROS"}


def items(db: DB) -> list[dict]:
    return json.loads(db.get_meta("free_sessions") or "[]")


def _save(db: DB, rows: list[dict]) -> None:
    db.set_meta("free_sessions", json.dumps(sorted(rows, key=lambda x: (x["date"], x["id"]))))


def _check(course: dict) -> None:
    errs = pe.validate(course)
    if errs:
        raise pe.PlanError(" ; ".join(errs[:5]))


def _day(text: str) -> str:
    try:
        d = date.fromisoformat(str(text))
    except ValueError:
        raise pe.PlanError("Date requise.") from None
    if d < date.today():
        raise pe.PlanError("Choisis aujourd'hui ou un jour à venir.")
    if d > date.today() + timedelta(days=366):
        raise pe.PlanError("Choisis un jour dans l'année qui vient.")
    return d.isoformat()


def add(db: DB, day: str, course: dict, source: dict | None = None) -> dict:
    """Puts a session on a day of the calendar. `source`: what it was made from (catalogue key and settings), to edit it."""
    _check(course)
    rows = items(db)
    row = {"id": "s" + secrets.token_hex(5), "date": _day(day),
           "course": copy.deepcopy(course), "source": source or {}, "created": now_iso(), "sent": []}
    _save(db, [*rows, row])
    return row


def get(db: DB, sid: str) -> dict:
    row = next((x for x in items(db) if x["id"] == sid), None)
    if not row:
        raise pe.PlanError("Cette séance n'est plus dans ton calendrier.")
    return row


def update(db: DB, sid: str, day: str | None = None, course: dict | None = None, source: dict | None = None) -> dict:
    row = get(db, sid)
    if row["date"] < date.today().isoformat():
        raise pe.PlanError("Jour passé : la séance ne se modifie plus.")
    if course is not None:
        _check(course)
        row["course"], row["source"] = copy.deepcopy(course), source or row.get("source") or {}
    if day:
        row["date"] = _day(day)
    _save(db, [row if x["id"] == sid else x for x in items(db)])
    return row


def delete(db: DB, sid: str) -> None:
    get(db, sid)
    _save(db, [x for x in items(db) if x["id"] != sid])


def on(db: DB, since: str, until: str) -> dict[str, list[dict]]:
    """Free sessions by day, between two dates."""
    out: dict[str, list[dict]] = {}
    for x in items(db):
        if since <= x["date"] <= until:
            out.setdefault(x["date"], []).append(x)
    return out


def upcoming(db: DB, days: int = 60) -> list[dict]:
    today = date.today()
    return [x for x in items(db) if today.isoformat() <= x["date"] <= (today + timedelta(days=days)).isoformat()]


# ---- COROS ------------------------------------------------------------------------------------------------------

def payload(course: dict) -> dict:
    """The course as COROS takes it outside a plan: ASCII name and description, no dayNo."""
    c = pe.to_coros(course, 0)
    c.pop("dayNo", None)
    return c


def fingerprint(where: str, course: dict, day: str | None) -> str:
    return hashlib.sha1(json.dumps([where, day if where == "date" else None, payload(course)], sort_keys=True).encode()).hexdigest()[:16]


def sent(db: DB) -> list[dict]:
    return json.loads(db.get_meta("coros_sent") or "[]")


def prepare(db: DB, course: dict, where: str, day: str | None = None) -> dict:
    """What would be sent, after the same checks as the sending itself; refuses what was already sent."""
    if where not in WHERE:
        raise pe.PlanError("Envoi inconnu.")
    _check(course)
    args = {"course": payload(course)}
    if where == "date":
        d = date.fromisoformat(_day(day or ""))
        if d > date.today() + timedelta(days=COROS_DAYS):
            raise pe.PlanError(f"COROS accepte une séance programmée jusqu'à {COROS_DAYS} jours à l'avance.")
        args["date"] = d.strftime("%Y%m%d")
    key = fingerprint(where, course, day)
    if any(x["key"] == key for x in sent(db)):
        raise pe.PlanError("Cette séance est déjà " + ("programmée ce jour-là sur COROS." if where == "date" else "dans ta bibliothèque COROS."))
    return {"tool": "createScheduledWorkout" if where == "date" else "createSingleWorkout", "args": args, "key": key}


async def send(s: Settings, db: DB, course: dict, where: str, day: str | None = None, sid: str | None = None, client=None) -> str:
    """Sends a session to COROS once. `client`: an open COROS client (tests pass a fake); by default one is opened."""
    from coach.sources import coros
    job = prepare(db, course, where, day)

    async def run(c):
        return await c.call(job["tool"], job["args"])
    if client is not None:
        msg = await run(client)
    else:
        async with coros.client(s) as c:
            msg = await run(c)
    db.set_meta("coros_sent", json.dumps([*sent(db), {"key": job["key"], "where": where, "date": day if where == "date" else None,
                                                       "name": course["courseName"], "at": now_iso(), "session": sid}]))
    if sid:
        rows = items(db)
        for x in rows:
            if x["id"] == sid:
                x["sent"] = [*x.get("sent", []), {"where": where, "date": day if where == "date" else None, "at": now_iso()}]
        _save(db, rows)
    return msg
