"""The app end to end over its API: screens, profile, goals, athletes, imports, plan edits and the local-only guard."""
import gzip
import io
import json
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
    assert api.get("/api/goals").json()["goals"] == [] and s["profile"]["name"] == "" and s["profile"]["sex"] is None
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
    assert api.get("/api/goals").json()["goals"] == []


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
    for g in ({"kind": "course", "date": day, "distance_m": 42195, "target_s": 14400}, {"kind": "trail", "date": day, "distance_m": 45000, "ascent_m": 2500},
              {"kind": "volume", "value": 40}, {"kind": "regularite", "value": 3}, {"kind": "vma", "value": 16}):
        gid = api.post("/api/goals", json={**g, "primary": True}).json()["id"]
        t = api.get("/api/today").json()
        assert t["goal"]["id"] == gid and gid not in [x["id"] for x in t["other_goals"]]
        assert sum(x["main"] for x in api.get("/api/goals").json()["goals"]) == 1
    assert api.delete(f"/api/goals/{gid}").status_code == 200
    assert api.post("/api/goals", json={"kind": "course", "distance_m": 10000}).status_code == 400
    assert api.post("/api/goals", json={"kind": "course", "date": day, "distance_m": 10000, "target_s": 900}).status_code == 400


def test_old_goals_with_two_times_keep_the_first(tmp_path):
    from coach.db import DB
    db = DB(tmp_path / "g.sqlite")
    day = (TODAY + timedelta(days=60)).isoformat()
    old = {"id": "x", "kind": "course", "label": "Dix", "date": day, "distance_m": 10000}
    db.set_meta("goals", json.dumps([{**old, "target_a": 2400, "target_b": 2490}, {**old, "id": "y", "target_b": 2500}]))
    assert [g.target_s for g in goals.all_goals(db)] == [2400, 2500]


def test_estimate_while_writing_a_goal(api):
    r = api.get("/api/estimate?distance_m=21097").json()
    assert r["estimate"] is None or r["low"] <= r["estimate"] <= r["high"]
    assert api.get("/api/estimate?distance_m=10").status_code == 422


def test_records_use_the_mean_pace_of_runs_without_detail(tmp_path):
    from coach import history
    from coach.db import DB
    db = DB(tmp_path / "r.sqlite")
    run = {"sport_type": 100, "type": "Course", "source": "coros", "start_ts": 0, "fit_path": None}
    db.upsert_activity({**run, "label_id": "1", "date": "2025-11-10", "distance_km": 21.3, "duration_s": 6390, "avg_pace": 300})
    db.upsert_activity({**run, "label_id": "2", "sport_type": 102, "date": "2025-11-12", "distance_km": 21.3, "duration_s": 5000, "avg_pace": 235})
    best = history.best_times(db)
    assert best[21097]["approx"] and round(best[21097]["time"]) == 6329 and best[21097]["label_id"] == "1" and 1000 not in best
    assert history.coverage(db) == {"detailed": 0, "runs": 2}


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

def planned(api, week):
    return {d["date"]: [c["name"] for c in d["planned"]] for d in api.get(f"/api/plan?week={week}").json()["week"]["days"]}


def change(api, day, op, keep=True):
    r = api.post("/api/plan/change", json={"day": day, "op": op, "keep": keep})
    assert r.status_code == 200, r.text
    return r.json()


def test_plan_in_the_app_changes_at_once_and_can_be_undone(api):
    local_plan(api)
    week = [w["start"] for w in api.get("/api/plan").json()["weeks"] if w["planned"]][1]
    before = planned(api, week)
    d0, d1, d2 = list(before)[:3]
    op = {"type": "template", "template": "footing", "params": {"km": 7}}
    assert change(api, d0, op, keep=False)["changes"][0]["after"][0]["km"] == 7 and planned(api, week) == before  # a preview keeps nothing
    assert change(api, d0, op)["applied"] == 1
    change(api, d0, {"type": "swap", "with": d1})
    assert planned(api, week)[d0] == before[d1] and planned(api, week)[d1][0].startswith("Footing 7")
    assert api.post("/api/plan/undo").json()["applied"] == 2
    assert planned(api, week)[d1] == before[d1]
    assert api.post("/api/plan/undo").status_code == 400  # only once
    change(api, d2, {"type": "add", "template": "footing", "params": {"km": 5}})
    assert len(planned(api, week)[d2]) == 2
    change(api, d2, {"type": "swap", "index": 1, "with": d0})  # one of the two sessions leaves
    assert planned(api, week)[d2] == before[d2] and len(planned(api, week)[d0]) == 2
    change(api, d2, {"type": "remove", "index": 0})
    assert planned(api, week)[d2] == []
    change(api, d1, {"type": "swap", "with": d2})  # onto a free day: it moves
    assert planned(api, week) | {d0: 0} == before | {d0: 0, d1: [], d2: before[d1]}


def half_plan(api, **more):
    day = TODAY - timedelta(days=TODAY.weekday()) + timedelta(weeks=12, days=6)
    prm = {"program": "course", "distance_m": 21097, "date": day.isoformat(), "weeks": 12, "run_days": [1, 3, 5, 6], "long_day": 6, "quality": 2,
           "start_km": 30, "peak_km": 48, "goal_time": 5700, "vma_kmh": 15.5, **more}
    r = api.post("/api/drafts", json={"params": prm, "keep": True}).json()
    return r["id"], day.isoformat()


def test_running_days_change_for_the_rest_of_the_plan(api):
    did, race = half_plan(api)
    api.post(f"/api/drafts/{did}/start", json={"where": "app"})
    weeks = [w["start"] for w in api.get("/api/plan").json()["weeks"] if w["planned"]]
    last = planned(api, weeks[-1])
    r = api.post("/api/plan/days", json={"run_days": [0, 2, 4, 5], "long_day": 5, "keep": True})
    assert r.status_code == 200, r.text
    for w in weeks[1:-1]:
        days = list(planned(api, w).values())
        assert [bool(x) for x in days] == [True, False, True, False, True, True, False] and days[5][0].startswith("Sortie longue")
    assert planned(api, weeks[-1]) == last and last[race][0].startswith("COURSE")
    assert api.get("/api/generator").json()["run_days"] == [0, 2, 4, 5]
    assert api.post("/api/plan/days", json={"run_days": [2], "long_day": 2}).status_code == 400


def test_more_runs_a_week_for_the_rest_of_the_plan(api):
    did, race = half_plan(api)
    api.post(f"/api/drafts/{did}/start", json={"where": "app"})
    weeks = [w["start"] for w in api.get("/api/plan").json()["weeks"] if w["planned"]]
    count = lambda w: sum(1 for x in planned(api, w).values() if x)  # noqa: E731
    km = lambda w: api.get(f"/api/plan?week={w}").json()["week"]["planned_km"]  # noqa: E731
    before = [count(w) for w in weeks]
    vol = [km(w) for w in weeks]
    r = api.post("/api/plan/days", json={"any_days": True, "long_day": 6, "sessions": 4, "sessions_end": 6, "keep": True})
    assert r.status_code == 200, r.text
    after = [count(w) for w in weeks]
    assert after[0] == before[0] and after[-1] == before[-1]  # this week and race week stay
    assert max(after[1:-1]) == 6 and after[1] <= after[-2]
    for w, v in zip(weeks[1:-1], vol[1:-1]):
        assert abs(km(w) - v) <= max(6, 0.15 * v)  # about the same volume: short footings grow to 4 km at least
    assert api.get("/api/generator").json()["any_days"] is True
    assert api.post("/api/plan/days", json={"run_days": [1, 3, 6], "sessions": 3, "sessions_end": 5}).status_code == 400


def test_the_plan_follows_another_race_time(api):
    did, race = half_plan(api)
    api.post(f"/api/drafts/{did}/start", json={"where": "app"})
    assert abs(api.get("/api/goals").json()["plan_race"]["time_s"] - 5700) < 25
    r = api.post("/api/plan/target", json={"time_s": 5400, "keep": True}).json()
    assert r["applied"] == r["days"] > 1
    assert abs(api.get("/api/goals").json()["plan_race"]["time_s"] - 5400) < 25
    assert api.post("/api/plan/target", json={"time_s": 5400}).json()["days"] == 0
    assert api.post("/api/plan/change", json={"day": race, "op": {"type": "remove", "index": 0}}).status_code == 400


def test_a_missed_race_is_not_suggested_again(api):
    from coach import plan_builder as pb
    from coach import plan_edit as pe
    from coach.config import Settings
    from coach.db import DB
    did, _ = half_plan(api)  # creates the database
    s = Settings()
    db = DB(s.data_dir / "coach.sqlite")
    pb.activate_local(db, did)
    assert pe.day_courses(db.plan_days(TODAY.isoformat())[-1])  # the same database as the app
    race = {"sportType": 1, "courseName": "COURSE - Dix", "sections": [pe.section("work", "distance", 10000, (238, 250))]}
    db.upsert_plan_day((TODAY - timedelta(days=1)).isoformat(), 0, False, [{"status": "Not started", "name": "COURSE - Dix", "json": race}])
    assert not [x for x in pe.suggestions(db, s) if "manquée" in x["title"]]


def test_two_hard_sessions_only_when_the_volume_allows(api):
    did, _ = half_plan(api, start_km=28, peak_km=50)
    weeks = api.get(f"/api/drafts/{did}").json()["weeks"]
    hard = [sum(c["name"].startswith(("VMA", "Seuil", "Tempo", "Allure")) for d in w["days"] for c in d["courses"]) for w in weeks]
    assert hard[0] == 1 and weeks[0]["km"] <= 28 * 1.25 and min(c["km"] for w in weeks[:-1] for d in w["days"] for c in d["courses"]) >= 5
    assert any("en allure" in c["name"] for w in weeks for d in w["days"] for c in d["courses"])


def test_a_draft_is_edited_like_a_plan(api):
    did, race = half_plan(api)
    cells = lambda: {d["date"]: [c["name"] for c in d["courses"]] for w in api.get(f"/api/drafts/{did}").json()["weeks"] for d in w["days"]}  # noqa: E731
    put = lambda day, op, **k: api.put(f"/api/drafts/{did}/days/{day}", json={"op": op, **k})  # noqa: E731
    was = cells()
    mon, tue = list(was)[7:9]
    assert put(tue, {"type": "swap", "with": mon}, keep=False).json()["changes"] and cells() == was
    put(tue, {"type": "swap", "with": mon})
    assert cells()[mon] == was[tue] and cells()[tue] == []
    put(tue, {"type": "add", "template": "footing", "params": {"km": 6}})
    put(mon, {"type": "remove", "index": 0})
    assert cells()[tue][0].startswith("Footing 6") and cells()[mon] == []
    assert put(tue, {"type": "swap", "with": race}).status_code == 400 and put("2020-01-01", {"type": "remove", "index": 0}).status_code == 400


def test_the_plan_screen_shows_every_week_and_what_is_followed(api):
    did, race = half_plan(api, vma_kmh=None)
    api.post(f"/api/drafts/{did}/start", json={"where": "app"})
    d = api.get("/api/plan").json()
    assert [w["no"] for w in d["calendar"]] == list(range(1, len(d["calendar"]) + 1))
    assert any(x["date"] == race and x["planned"][0]["race"] for x in d["calendar"][-1]["days"])
    assert d["follow"]["done"] == 0 and d["follow"]["sessions"] == sum(w["n_planned"] for w in d["calendar"])
    steps = next(c for w in d["calendar"] for x in w["days"] for c in x["planned"] if c["name"].startswith(("VMA", "Seuil")))["steps"]
    assert {q["k"] for q in steps} >= {"work"} and all(q["s"] > 0 and 0 < q["e"] <= 1.2 for q in steps)
    assert not [x for x in d["suggestions"] if "Recaler" in x["title"]]  # just written for this level
    lib = api.get("/api/library").json()["days"]
    assert lib and all(x["date"] >= TODAY.isoformat() and "@" not in x["what"] for x in lib)


def test_the_target_time_of_a_new_plan_becomes_the_goal(api):
    _, race = half_plan(api)  # creates the profile's data
    api.post("/api/goals", json={"kind": "course", "label": "Semi", "distance_m": 21097, "date": race, "main": True})
    half_plan(api, goal_time=5580)
    assert next(g for g in api.get("/api/goals").json()["goals"] if g["date"] == race)["target_s"] == 5580


def test_chances_grow_with_an_easier_target():
    o = screens.odds({"projected": 5500, "low": 5300, "high": 5700})
    assert o[0][1] < 0.05 and o[-1][1] > 0.95 and [p for _, p in o] == sorted(p for _, p in o) and screens.odds(None) == []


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


def test_the_run_home_and_the_warm_up_are_not_reps():
    a = Athlete(hr_max=190, hr_rest=50, lthr=170, threshold_pace=256)
    base = {"distance_m": 13000, "moving_s": 3870, "avg_pace": 297, "zones_hr": {}}
    laps = [_rep(480, 267), _rep(480, 266), _rep(480, 261), _rep(1000, 284)]
    assert describe_done({**base, "quality_segments": laps}, a)["label"] == "Seuil · 3 × 1,8 km"
    flux = [_rep(160, 284, source="flux"), _rep(330, 284, source="flux"), _rep(1320, 254, source="flux")]
    assert describe_done({**base, "moving_s": 2870, "avg_pace": 273, "quality_segments": flux}, a)["label"] == "Seuil · 5,2 km continu"


def test_a_steady_run_cut_by_traffic_lights_is_one_run():
    a = Athlete(hr_max=190, hr_rest=50, lthr=170, threshold_pace=256)
    cut = [_rep(s, p, source="flux") for s, p in ((100, 290), (75, 287), (267, 281), (234, 286), (103, 287), (571, 279), (326, 270))]
    d = describe_done({"distance_m": 10100, "moving_s": 2890, "avg_pace": 286, "zones_hr": {}, "quality_segments": cut}, a)
    assert d["label"] == "Tempo · 10,1 km continu"


def test_planned_sessions_are_named_after_their_purpose():
    a = Athlete(hr_max=190, hr_rest=50, lthr=170, threshold_pace=280)
    run = {"sportType": 1, "sections": [{"sectionType": 2, "targetType": 1, "targetValue": 9000, "intensityType": 2, "intensityValueStart": 340, "intensityValueEnd": 380}]}
    assert screens._course_label({**run, "courseName": "Sortie longue 9 km"}, a) == "Sortie longue"
    assert screens._course_label({**run, "courseName": "Footing 9 km"}, a) == "Footing"
