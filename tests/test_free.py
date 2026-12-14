"""Sessions outside the plan: on the calendar without a plan, and sent to COROS once, with a fake client."""
import asyncio
from datetime import date, timedelta

import pytest

from coach import actions, free
from coach import plan_edit as pe
from tests.test_app import api  # noqa: F401 - fixture

TODAY = date.today()


class FakeCoros:
    def __init__(self):
        self.calls = []

    async def call(self, tool, args):
        self.calls.append((tool, args))
        return "Workout created successfully."


def ctx(api_):  # noqa: ARG001
    from coach import athletes
    return athletes.open_athlete(None)


def test_a_catalogue_session_goes_on_the_calendar_without_a_plan(api):  # noqa: F811
    day = (TODAY + timedelta(days=3)).isoformat()
    prev = api.post("/api/free/preview", json={"params": {"key": "1000", "level": -1}}).json()["course"]
    assert prev["name"].startswith("VMA longue") and prev["vma_pct"]
    r = api.post("/api/free", json={"day": day, "params": {"key": "1000", "reps": 4}})
    assert r.status_code == 200, r.text
    sid = r.json()["id"]
    week = api.get(f"/api/plan?week={day}").json()["week"]
    assert [x["name"] for d in week["days"] for x in d["free"]] == ["VMA longue 4 × 1 km"]
    assert api.get("/api/plan").json()["free"][0]["id"] == sid
    # moved, changed, then removed
    later = (TODAY + timedelta(days=5)).isoformat()
    assert api.put(f"/api/free/{sid}", json={"day": later, "params": {"key": "400"}}).json()["date"] == later
    assert api.get("/api/free").json()["items"][0]["course"]["name"].startswith("VMA courte")
    assert api.post("/api/free", json={"day": (TODAY - timedelta(days=1)).isoformat(), "params": {"key": "400"}}).status_code == 400
    assert api.delete(f"/api/free/{sid}").status_code == 200
    assert api.get("/api/free").json()["items"] == []


def test_free_sessions_outlive_a_change_of_plan(api):  # noqa: F811
    from tests.test_app import half_plan
    day = (TODAY + timedelta(days=2)).isoformat()
    api.post("/api/free", json={"day": day, "params": {"key": "seuil-10"}})
    did, _ = half_plan(api)
    api.post(f"/api/drafts/{did}/start", json={"where": "app"})
    api.post("/api/plan/leave")
    assert len(api.get("/api/free").json()["items"]) == 1


def test_coros_gets_a_session_once_and_without_day_number(api):  # noqa: F811
    s, db = ctx(api)
    fake = FakeCoros()
    day = (TODAY + timedelta(days=4)).isoformat()
    check = api.post("/api/free/coros", json={"where": "date", "day": day, "params": {"key": "30-30"}}).json()
    assert check["date"] == day and fake.calls == []  # a check sends nothing
    actions.free_coros(db, s, "date", day, {"key": "30-30"}, keep=True, client=fake)
    tool, args = fake.calls[0]
    assert tool == "createScheduledWorkout" and args["date"] == day.replace("-", "")
    assert "dayNo" not in args["course"] and args["course"]["courseName"] and args["course"]["courseDescription"]
    assert all(c.isascii() for c in args["course"]["courseName"] + args["course"]["courseDescription"])
    with pytest.raises(pe.PlanError, match="déjà"):
        actions.free_coros(db, s, "date", day, {"key": "30-30"}, keep=True, client=fake)
    assert len(fake.calls) == 1
    actions.free_coros(db, s, "library", None, {"key": "30-30"}, keep=True, client=fake)
    assert fake.calls[1][0] == "createSingleWorkout" and "date" not in fake.calls[1][1]
    with pytest.raises(pe.PlanError):
        actions.free_coros(db, s, "date", (TODAY + timedelta(days=95)).isoformat(), {"key": "30-30"}, client=fake)
    assert api.post("/api/free/coros", json={"where": "library", "params": {"key": "30-30"}}).status_code == 400  # already there


def test_more_than_twenty_reps_is_refused_before_sending(api):  # noqa: F811
    s, db = ctx(api)
    c = actions.free_course(db, s, {"key": "30-30"})
    c["sections"][1]["repeats"] = 24
    with pytest.raises(pe.PlanError):
        free.prepare(db, c, "library")
    fake = FakeCoros()
    with pytest.raises(pe.PlanError):
        asyncio.run(free.send(s, db, c, "library", client=fake))
    assert fake.calls == []
