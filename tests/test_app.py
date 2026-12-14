"""The app end to end over its API: screens, profile, goals, athletes, imports, plan edits and the local-only guard."""
import gzip
import io
import time
import zipfile
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from coach import athletes, goals, profile, screens
from coach.api import WEB, app
from coach.metrics.zones import Athlete
from coach.verdict import describe_done
from tests.synth import vo2_segments, write_fit

SCREENS = ["state", "today", "activities", "form", "recovery", "sleep", "progress", "volume", "settings", "plan", "generator", "library"]
TODAY = date.today()


@pytest.fixture
def api(tmp_path, monkeypatch):
    for k in ("ATHLETE_HR_MAX", "ATHLETE_HR_REST", "ATHLETE_LTHR", "ATHLETE_THRESHOLD_PACE", "ATHLETE_SEX", "GOAL_LABEL", "GOAL_DATE",
              "GOAL_DISTANCE_M", "GOAL_TIME_A", "GOAL_TIME_B", "COACH_ATHLETE", "COACH_HOSTS"):
        monkeypatch.setenv(k, "")  # empty rather than absent: the developer's own .env must not leak in
    monkeypatch.setenv("COACH_DATA_DIR", str(tmp_path / "d"))
    return TestClient(app, headers={"x-coach": "1"})


def fit(path, days_ago=1, **kw):
    start = datetime.combine(TODAY - timedelta(days=days_ago), datetime.min.time(), timezone.utc) + timedelta(hours=9)
    return write_fit(path, vo2_segments(), start=start, **kw).read_bytes()


def wait(api, job):
    for _ in range(200):
        j = api.get(f"/api/jobs/{job}").json()
        if j["status"] != "running":
            return j
        time.sleep(0.05)
    raise AssertionError("job too long")


def loaded(api, tmp_path):
    assert len(api.post("/api/import?name=a.fit", content=fit(tmp_path / "a.fit")).json()["imported"]) == 1
    assert wait(api, api.post("/api/jobs/analyze").json()["job"])["status"] == "done"


def local_plan(api):
    end = TODAY - timedelta(days=TODAY.weekday()) + timedelta(weeks=8, days=6)
    prm = {"program": "foncier", "date": end.isoformat(), "weeks": 8, "run_days": [0, 1, 2, 3, 4, 5, 6], "quality": 1, "start_km": 40, "peak_km": 50}
    r = api.post("/api/drafts", json={"params": prm, "keep": True})
    assert r.status_code == 200, r.text
    assert api.post(f"/api/drafts/{r.json()['id']}/start", json={"where": "app"}).status_code == 200


@pytest.mark.parametrize("screen", SCREENS)
def test_every_screen_works_for_someone_new(api, screen):
    assert api.get(f"/api/{screen}").status_code == 200


def test_every_screen_works_with_one_run(api, tmp_path):
    loaded(api, tmp_path)
    for s in [*SCREENS, "report"]:
        assert api.get(f"/api/{s}").status_code == 200, s
    row = api.get("/api/activities").json()["rows"][0]
    assert row["distance_km"] > 5 and row["kind_fr"] == "VMA courte"
    d = api.get(f"/api/activities/{row['label_id']}").json()
    assert d["streams"]["speed"] and len(d["segments"]) == 6


def test_nothing_personal_by_default(api):
    s = api.get("/api/settings").json()
    assert s["goals"] == [] and s["profile"]["name"] == "" and s["profile"]["sex"] is None
    assert api.get("/api/today").json()["goal"] is None


def test_coordinates_keep_their_precision(api, tmp_path):
    def route(d, total):
        return 45.76432 + d / 111_320, 4.83571 + d * 0, 150 + d * 0
    api.post("/api/import?name=a.fit", content=fit(tmp_path / "a.fit", route=route))
    wait(api, api.post("/api/jobs/analyze").json()["job"])
    pts = api.get("/api/activities").json()["rows"][0]["track"]
    assert len({p[0] for p in pts}) == len(pts)  # rounding to 3 decimals turned routes into stairs


# ---- access --------------------------------------------------------------------------------------------------

def test_only_local_pages_get_in(api):
    assert api.get("/api/state", headers={"host": "evil.example"}).status_code == 403
    assert TestClient(app).post("/api/athletes", json={"name": "X"}).status_code == 403
    for slug in ("../x", "inconnu", "/etc"):
        assert api.get("/api/state", headers={"x-athlete": slug}).status_code == 404


def test_interface_is_served_without_outside_resources(api):
    r = api.get("/")
    assert r.status_code == 200 and "script-src" not in r.text and "default-src 'self'" in r.headers["content-security-policy"]
    for p in [*WEB.rglob("*.js"), *WEB.rglob("*.css"), WEB / "index.html"]:
        assert api.get("/" + p.relative_to(WEB).as_posix()).status_code == 200
        outside = [ln for ln in p.read_text().splitlines() if "https://" in ln and "tile.openstreetmap.org" not in ln]
        assert not outside, p
    assert api.get("/../coach/api.py").status_code == 404


# ---- athletes ------------------------------------------------------------------------------------------------

def test_athletes_share_nothing(api, tmp_path):
    loaded(api, tmp_path)
    slug = api.post("/api/athletes", json={"name": "Zoé Martin"}).json()["slug"]
    assert slug == "zoe-martin" and api.post("/api/athletes", json={"name": "Zoé Martin"}).json()["slug"] == "zoe-martin-2"
    h = {"x-athlete": slug}
    assert api.get("/api/state", headers=h).json()["has_data"] is False
    api.post("/api/goals", json={"kind": "volume", "value": 30, "primary": True}, headers=h)
    assert api.get("/api/settings").json()["goals"] == []


def test_env_profile_is_for_the_main_athlete_only(api, monkeypatch):
    monkeypatch.setenv("ATHLETE_HR_MAX", "201")
    slug = athletes.create("Autre")
    assert athletes.open_athlete(None)[0].hr_max == 201 and athletes.open_athlete(slug)[0].hr_max is None


# ---- profile and goals ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("bad", [{"hr_max": 300}, {"threshold_pace": 20}, {"sex": "Z"}, {"run_days": [9]}, {"zone_method": "x"},
                                 {"zone_method": "perso", "zone_edges": [150, 140, 160, 170]}, {"birth_year": "abc"}])
def test_profile_refuses_impossible_values(api, bad):
    r = api.put("/api/profile", json=bad)
    assert r.status_code == 400 and r.json()["detail"]
    assert profile.load(athletes.open_athlete()[1]) == profile.Profile()


def test_profile_changes_zones(api):
    assert api.put("/api/profile", json={"zone_method": "perso", "zone_edges": [130, 145, 160, 175]}).status_code == 200
    z = api.get("/api/settings").json()["zones"]
    assert [x["hr_hi"] for x in z[:4]] == [130, 145, 160, 175]


def test_goals_of_every_kind(api):
    day = (TODAY + timedelta(days=90)).isoformat()
    for g in ({"kind": "course", "date": day, "distance_m": 42195, "target_b": 14400}, {"kind": "trail", "date": day, "distance_m": 45000, "ascent_m": 2500},
              {"kind": "volume", "value": 40}, {"kind": "regularite", "value": 3}, {"kind": "vma", "value": 16}):
        gid = api.post("/api/goals", json={**g, "primary": True}).json()["id"]
        t = api.get("/api/today").json()
        assert t["goal"]["id"] == gid and gid not in [x["id"] for x in t["other_goals"]]
        assert sum(x["primary"] for x in api.get("/api/settings").json()["goals"]) == 1
    assert api.delete(f"/api/goals/{gid}").status_code == 200
    assert api.post("/api/goals", json={"kind": "course", "distance_m": 10000}).status_code == 400
    assert api.post("/api/goals", json={"kind": "course", "date": day, "distance_m": 10000, "target_a": 2500, "target_b": 2400}).status_code == 400


def test_climb_counts_in_a_trail_goal():
    assert goals.Goal("x", "trail", "T", distance_m=30000, ascent_m=1500).flat_distance_m == 45000


# ---- imports -------------------------------------------------------------------------------------------------

def test_import_accepts_archives_and_skips_duplicates(api, tmp_path):
    raw, buf = fit(tmp_path / "a.fit"), io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("activities/1.fit.gz", gzip.compress(raw))
        z.writestr("activities/2.fit", fit(tmp_path / "b.fit", days_ago=3))
        z.writestr("notes.txt", "x")
    assert len(api.post("/api/import?name=e.zip", content=buf.getvalue()).json()["imported"]) == 2
    assert api.post("/api/import?name=a.fit", content=raw).json() == {"imported": [], "known": 1, "errors": []}
    assert api.post("/api/import?name=a.txt", content=b"x").status_code == 400
    assert api.post("/api/import?name=a.fit", content=b"not a fit file").json()["errors"]


# ---- plan ----------------------------------------------------------------------------------------------------

def test_plan_in_the_app_is_edited_then_confirmed(api):
    local_plan(api)
    plan = api.get("/api/plan").json()
    weeks = [w["start"] for w in plan["weeks"] if w["planned"]]
    days = api.get(f"/api/plan?week={weeks[1]}").json()["week"]["days"]
    d0, d1 = [d["date"] for d in days if d["planned"]][:2]
    before = {d["date"]: d["planned"][0]["name"] for d in days if d["planned"]}
    op = {"type": "template", "template": "footing", "params": {"km": 7}}
    r = api.post("/api/plan/change", json={"day": d0, "op": op}).json()
    assert r["pending"] == 0 and r["changes"][0]["after"][0]["km"] == 7  # a preview keeps nothing
    api.post("/api/plan/change", json={"day": d0, "op": op, "keep": True})
    assert wait(api, api.post("/api/plan/push").json()["job"])["status"] == "done"
    api.post("/api/plan/change", json={"day": d0, "op": {"type": "swap", "with": d1}, "keep": True})
    assert api.get("/api/state").json()["pending"] == 2
    wait(api, api.post("/api/plan/push").json()["job"])
    after = {d["date"]: d["planned"][0]["name"] for d in api.get(f"/api/plan?week={weeks[1]}").json()["week"]["days"] if d["planned"]}
    assert after[d0] == before[d1] and after[d1].startswith("Footing 7")


@pytest.mark.parametrize("op", [{"type": "adjust", "volume_pct": 400}, {"type": "adjust", "shift_s": 90}, {"type": "nope"},
                                {"type": "template", "template": "vma", "params": {"pace": [60, 90]}}, {"type": "workout", "params": {"key": "nope"}}])
def test_plan_refuses_impossible_changes(api, op):
    local_plan(api)
    week = [w["start"] for w in api.get("/api/plan").json()["weeks"] if w["planned"]][1]
    day = next(d["date"] for d in api.get(f"/api/plan?week={week}").json()["week"]["days"] if d["planned"])
    assert api.post("/api/plan/change", json={"day": day, "op": op, "keep": True}).status_code == 400
    assert api.get("/api/state").json()["pending"] == 0


def test_past_days_never_change(api):
    local_plan(api)
    assert api.post("/api/plan/change", json={"day": (TODAY - timedelta(days=1)).isoformat(), "op": {"type": "adjust", "volume_pct": 80}}).status_code == 400


def test_race_plan_adds_up(api):
    r = api.post("/api/race", json={"distance_m": 21097, "target_s": 6000}).json()
    assert len(r["rows"]) == 22 and abs(r["rows"][-1]["split"] - 6000) < 5 and r["weather"] is None
    assert api.post("/api/race", json={"distance_m": 10000, "target_s": 60}).status_code == 400


# ---- session type ---------------------------------------------------------------------------------------------

def _rep(sec, pace, grade=0.0, source="tour"):
    return {"duration_s": sec, "distance_m": sec * 1000 / pace, "avg_pace": pace, "grade": grade, "source": source, "start_idx": 0, "end_idx": sec}


def test_short_reps_and_downhill_laps_are_reps():
    a = Athlete(hr_max=190, hr_rest=50, lthr=170, threshold_pace=280)
    base = {"distance_m": 9000, "moving_s": 3000, "avg_pace": 333, "zones_hr": {}}
    assert describe_done({**base, "quality_segments": [_rep(30, 235)] * 12}, a)["label"] == "VMA courte · 12 × 30 s"
    assert describe_done({**base, "quality_segments": [_rep(20, 235)] * 6}, a)["category"] == "Footing + accélérations"
    laps = [_rep(70, 235, grade=-0.05 if i == 3 else 0.0) for i in range(10)]
    assert describe_done({**base, "quality_segments": laps}, a)["structure"].startswith("10 ×")


def test_planned_sessions_are_named_after_their_purpose():
    a = Athlete(hr_max=190, hr_rest=50, lthr=170, threshold_pace=280)
    run = {"sportType": 1, "sections": [{"sectionType": 2, "targetType": 1, "targetValue": 9000, "intensityType": 2, "intensityValueStart": 340, "intensityValueEnd": 380}]}
    assert screens._course_label({**run, "courseName": "Sortie longue 9 km"}, a) == "Sortie longue"
    assert screens._course_label({**run, "courseName": "Footing 9 km"}, a) == "Footing"
