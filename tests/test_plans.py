"""Which plan a run is compared to, and when a plan stops counting: switched off, abandoned, or finished and barely followed."""
import json
from datetime import date, timedelta

from coach import plans
from tests.test_app import api  # noqa: F401 - fixture

TODAY = date.today()
iso = date.isoformat


def ctx():
    from coach import athletes
    return athletes.open_athlete(None)


def _course(name="Footing 8 km"):
    return {"status": "Not started", "name": name, "json": {"courseName": name, "sportType": 1}}


def test_old_planned_days_become_a_plan_and_a_coros_id_never_shows(api):  # noqa: F811
    s, db = ctx()
    start = TODAY - timedelta(days=120)
    for i in range(0, 40, 2):
        db.upsert_plan_day(iso(start + timedelta(days=i)), i, False, [_course()])
    db.set_meta("plan", json.dumps({"id": "SECRET-ID-123", "source": "coros", "name": "Nouveau", "start": iso(TODAY), "end": iso(TODAY + timedelta(days=60))}))
    v = plans.view(db)
    assert [p["name"].split(" ")[0] for p in v] == ["Nouveau", "Plan"] and v[0]["current"]
    assert "SECRET" not in json.dumps(v) and "SECRET" not in api.get("/api/plans").text
    old = v[1]
    assert old["state"] == "terminé" and old["counted"]  # no rate yet: the app does not guess


def test_a_finished_plan_barely_followed_stops_counting_unless_turned_on(api):  # noqa: F811
    s, db = ctx()
    p = {"key": "k", "name": "10 km", "start": iso(TODAY - timedelta(days=90)), "end": iso(TODAY - timedelta(days=10)), "source": "coros",
         "follow": None, "abandoned": None, "rate": 0.2}
    day = iso(TODAY - timedelta(days=30))
    assert not plans.followed(p, day)
    assert plans.followed({**p, "follow": True}, day)
    assert plans.followed({**p, "rate": 0.8}, day)
    assert not plans.followed({**p, "rate": 0.8, "follow": False}, day)
    ab = {**p, "rate": 0.8, "abandoned": iso(TODAY - timedelta(days=60))}
    assert plans.followed(ab, iso(TODAY - timedelta(days=70))) and not plans.followed(ab, day)
    assert "abandonné" in plans.why_not(ab, day)


def test_switching_a_plan_off_takes_its_marks_and_missed_sessions_away(api):  # noqa: F811
    from coach import screens
    s, db = ctx()
    monday = TODAY - timedelta(days=TODAY.weekday())
    day = iso(monday - timedelta(days=3))
    db.upsert_plan_day(day, 0, False, [_course()])
    db.set_meta("plan", json.dumps({"id": "x", "source": "local", "name": "P", "start": iso(monday - timedelta(days=7)), "end": iso(TODAY + timedelta(days=30))}))
    w = screens.week(db, s, monday - timedelta(days=7))
    assert next(x for x in w["days"] if x["date"] == day)["status"] == "manquée"
    ref = plans.view(db)[0]["ref"]
    r = api.post(f"/api/plans/{ref}", json={"what": "follow", "value": False})
    assert r.status_code == 200 and not r.json()["plan"]["counted"]
    w = screens.week(db, s, monday - timedelta(days=7))
    assert next(x for x in w["days"] if x["date"] == day)["status"] == "non suivi"
    assert api.post(f"/api/plans/{ref}", json={"what": "abandon", "value": iso(monday - timedelta(days=30))}).status_code == 400
    assert api.post(f"/api/plans/{ref}", json={"what": "follow", "value": None}).json()["plan"]["counted"]
    assert api.post("/api/plans/nope", json={"what": "resume"}).status_code == 400
