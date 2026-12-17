from datetime import date

import pytest

from coach import plan_builder as pb
from coach import plan_edit as pe


@pytest.mark.parametrize("goal,weeks,race", [("Semi-marathon", 12, date(2027, 4, 11)), ("10 km", 8, date(2027, 3, 7)),
                                              ("Marathon", 16, date(2027, 10, 31)), ("5 km", 6, date(2027, 2, 14))])
def test_generated_plans_are_valid_coros_plans(goal, weeks, race):
    p = pb.Params(name=f"Test {goal}", goal=goal, race_date=race, weeks=weeks, start_km=45, peak_km=65, goal_time=pb.GOALS[goal] / 1000 * 250)
    plan = pb.build(p)
    start = date.fromisoformat(plan["start"])
    assert start.weekday() == 0 and sum(ph["weeks"] for ph in plan["phases"]) == weeks
    assert plan["phases"][0]["start"] == plan["start"] and plan["phases"][-1]["end"] == race.isoformat() or race.weekday() != 6
    assert race.isoformat() in plan["days"] and plan["days"][race.isoformat()][0]["courseName"].startswith("COURSE")
    for day, cs in plan["days"].items():
        for c in cs:
            assert pe.validate(c) == [], (day, c["courseName"], pe.validate(c))
    args = pb.to_coros({"plan": plan, "params": {"name": p.name}})
    assert args["planInfo"]["totalWeeks"] == weeks and all(c["dayNo"] >= 0 for c in args["courseList"])
    vols = plan["volumes"]
    assert len(vols) == weeks and max(vols) <= 65 * 1.07 and vols[-1] < vols[-3]


def test_weekly_structure_follows_run_days_and_quality():
    p = pb.Params(name="x", goal="10 km", race_date=date(2027, 3, 7), weeks=8, run_days=[1, 3, 5, 6], quality=3)
    plan = pb.build(p)
    start = date.fromisoformat(plan["start"])
    week2 = [date.fromisoformat(d).weekday() for d in plan["days"] if 7 <= (date.fromisoformat(d) - start).days < 14]
    assert sorted(week2) == [1, 3, 5, 6]


@pytest.mark.parametrize("program", list(pb.PROGRAMS))
@pytest.mark.parametrize("vma_kmh,days,km", [(9.5, [2, 6], (8, 15)), (13, [1, 3, 6], (20, 35)), (19, [0, 1, 2, 3, 5, 6], (80, 120))])
@pytest.mark.parametrize("race_day", [date(2027, 5, 30), date(2027, 5, 31), date(2027, 5, 26)])  # Sunday, Monday, Wednesday
def test_every_program_is_valid_for_very_different_runners(program, vma_kmh, days, km, race_day):
    p = pb.Params(name="x", program=program, race_date=race_day, weeks=9, distance_m=32000 if program == "trail" else 10000,
                  ascent_m=1800 if program == "trail" else 0, run_days=days, quality=2, start_km=km[0], peak_km=km[1],
                  vma=vma_kmh / 3.6, threshold_pace=1000 / (vma_kmh / 3.6 * 0.87))
    plan = pb.build(p)
    start = date.fromisoformat(plan["start"])
    for day, cs in plan["days"].items():
        assert 0 <= (date.fromisoformat(day) - start).days < 63
        assert (date.fromisoformat(day) <= race_day) or not p.is_race
        for c in cs:
            assert pe.validate(c) == [], (day, c["courseName"], pe.validate(c))
    assert p.is_race == (race_day.isoformat() in plan["days"] and plan["days"][race_day.isoformat()][0]["courseName"].startswith("COURSE"))
    if program in ("foncier", "vma", "course"):
        # what is written stays close to the volume asked for, including at 8 km a week
        assert max(plan["volumes"]) <= km[1] * 1.15 + 4, plan["volumes"]


def test_inconsistent_parameters_are_refused():
    for bad in ({"weeks": 2}, {"run_days": [1]}, {"start_km": 60, "peak_km": 40}, {"program": "sprint"}):
        with pytest.raises(pe.PlanError):
            pb.build(pb.Params(**{"name": "x", "race_date": date(2027, 5, 30), "weeks": 8, **bad}))


def test_days_are_chosen_when_they_do_not_matter():
    assert pb.pick_days(3, list(range(7)), 6) == [1, 3, 6]
    assert pb.pick_days(5, list(range(7)), 6) == [1, 2, 3, 5, 6]
    assert pb.pick_days(4, list(range(7)), 5) == [0, 1, 3, 5]  # the same week, turned around a Saturday long run
    for n in range(2, 8):
        days = pb.pick_days(n, list(range(7)), 6)
        assert len(days) == n and 6 in days
    assert pb.pick_days(3, [0, 2, 4, 5, 6], 6, prefer=[2, 4, 6]) == [2, 4, 6]  # the days already used, if as good


def test_runs_a_week_grow_from_start_to_end():
    p = pb.Params(name="x", goal="Semi-marathon", distance_m=21097, race_date=date(2027, 3, 28), weeks=15, any_days=True,
                  sessions_start=4, sessions_end=6, start_km=30, peak_km=55, vma=15.8 / 3.6, threshold_pace=262)
    asked = pb.sessions_per_week(p)
    assert asked[0] == 4 and max(asked) == 6 and asked[-1] < 6 and asked[-2] < 6  # taper and race week are lighter
    assert asked[3] <= asked[4]  # an easier week never has more runs than the next one
    plan = pb.build(p)
    assert plan["sessions"][0] >= 3 and max(plan["sessions"]) == 6
    assert "De 4 à 6 sorties par semaine" in plan["overview"]
    for cs in plan["days"].values():
        for c in cs:
            assert pe.validate(c) == []
            if c["courseName"].startswith("Footing"):
                assert pe.course_km(c) >= 4  # many runs never mean footings of 2 km


def test_more_runs_than_days_is_refused():
    with pytest.raises(pe.PlanError):
        pb.build(pb.Params(name="x", race_date=date(2027, 5, 30), weeks=8, run_days=[1, 3, 6], sessions_start=3, sessions_end=5))
