"""What the athlete trains for. A goal is a race (any distance, road or trail) or something without a finish line:
a weekly volume, a number of sessions a week, a VMA. Several can live together; one of them is the main goal, the
one predictions and plans look at."""
from __future__ import annotations

import json
import uuid
from dataclasses import asdict, dataclass, fields
from datetime import date, timedelta

from coach.config import Settings
from coach.db import DB

KINDS = {
    "course": "Course sur route ou piste",
    "trail": "Trail ou course avec dénivelé",
    "volume": "Volume hebdomadaire",
    "regularite": "Régularité",
    "vma": "VMA",
}
RACES = ("course", "trail")
UNITS = {"volume": "km/semaine", "regularite": "séances/semaine", "vma": "km/h"}
LIMITS = {"volume": (1, 400), "regularite": (1, 14), "vma": (6, 26)}


class GoalError(ValueError):
    pass


@dataclass
class Goal:
    id: str
    kind: str
    label: str
    date: str | None = None
    distance_m: float | None = None
    ascent_m: float = 0
    target_s: float | None = None  # time aimed at, if any: what is realistic is for the app to say
    value: float | None = None  # target of the goals that aren't a race
    primary: bool = False
    result_s: float | None = None
    archived: bool = False

    @property
    def is_race(self) -> bool:
        return self.kind in RACES

    @property
    def day(self) -> date | None:
        return date.fromisoformat(self.date) if self.date else None

    @property
    def flat_distance_m(self) -> float:
        """Flat distance costing about the same: 100 m of climb counts as 1 km (the usual km-effort)."""
        return (self.distance_m or 0) + 10 * (self.ascent_m or 0)

    @property
    def pace(self) -> float | None:
        return self.target_s / (self.distance_m / 1000) if self.target_s and self.distance_m else None


def _env_goal(s: Settings) -> list[Goal]:
    if not (s.goal_date and s.goal_distance_m):
        return []
    return [Goal(id="env", kind="course", label=s.goal_label or "Course", date=s.goal_date, distance_m=s.goal_distance_m,
                 target_s=s.goal_time, primary=True)]


def all_goals(db: DB, s: Settings | None = None) -> list[Goal]:
    raw = db.get_meta("goals")
    if raw is None:
        return _env_goal(s) if s else []  # .env goal of an existing install, until goals are edited in the app
    known = {f.name for f in fields(Goal)}
    # goals saved before version 2 had two times, ambitious (a) and realistic (b): the first one is kept
    return [Goal(**{"target_s": g.get("target_a") or g.get("target_b"), **{k: v for k, v in g.items() if k in known}}) for g in json.loads(raw)]


def _save(db: DB, goals: list[Goal]) -> None:
    db.set_meta("goals", json.dumps([asdict(g) for g in goals]))


def _num(v, what: str, lo: float, hi: float, required: bool = False) -> float | None:
    if v in (None, ""):
        if required:
            raise GoalError(f"{what} : valeur requise.")
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise GoalError(f"{what} : nombre attendu.") from None
    if not lo <= v <= hi:
        raise GoalError(f"{what} : entre {lo:g} et {hi:g}.")
    return v


def save_goal(db: DB, data: dict, s: Settings | None = None) -> Goal:
    goals = all_goals(db, s)
    old = next((g for g in goals if g.id == data.get("id")), None)
    merged = {**(asdict(old) if old else {}), **data}
    kind = merged.get("kind")
    if kind not in KINDS:
        raise GoalError("Type d'objectif inconnu.")
    g = Goal(id=old.id if old else uuid.uuid4().hex[:8], kind=kind, label=str(merged.get("label") or "").strip()[:80],
             primary=bool(merged.get("primary")), archived=bool(merged.get("archived")))
    if g.is_race:
        try:
            g.date = date.fromisoformat(str(merged.get("date"))).isoformat()
        except ValueError:
            raise GoalError("Date de la course : requise.") from None
        g.distance_m = _num(merged.get("distance_m"), "Distance (m)", 400, 400000, required=True)
        g.ascent_m = _num(merged.get("ascent_m"), "Dénivelé positif (m)", 0, 30000) or 0
        g.target_s = _num(merged.get("target_s"), "Temps visé (s)", 60, 400000)
        g.result_s = _num(merged.get("result_s"), "Résultat (s)", 60, 400000)
        if g.target_s and not 120 <= g.target_s / (g.distance_m / 1000) <= 1499:
            raise GoalError("Temps visé : il donne une allure impossible sur cette distance.")
    else:
        lo, hi = LIMITS[kind]
        g.value = _num(merged.get("value"), KINDS[kind], lo, hi, required=True)
        g.date = merged.get("date") or None
    g.label = g.label or (distance_label(g.distance_m) if g.is_race else KINDS[kind])
    goals = [g if x.id == g.id else x for x in goals] if old else [*goals, g]
    if g.primary:
        for x in goals:
            x.primary = x.id == g.id
    _save(db, goals)
    return g


def delete_goal(db: DB, goal_id: str, s: Settings | None = None) -> None:
    _save(db, [g for g in all_goals(db, s) if g.id != goal_id])


def distance_label(m: float | None) -> str:
    if not m:
        return "Course"
    for d, name in ((21097, "Semi-marathon"), (42195, "Marathon")):
        if abs(m - d) < 150:
            return name
    return f"{m / 1000:g} km".replace(".", ",")


def current(db: DB, s: Settings | None = None, today: date | None = None) -> Goal | None:
    """The main goal: the one marked so while it is ahead, else the next race, else the first other goal."""
    today = today or date.today()
    ahead = [g for g in all_goals(db, s) if not g.archived and (not g.is_race or (g.day and g.day >= today))]
    marked = next((g for g in ahead if g.primary), None)
    races = sorted((g for g in ahead if g.is_race), key=lambda g: g.date)
    return marked or (races[0] if races else ahead[0] if ahead else None)


def race(db: DB, s: Settings | None = None, today: date | None = None) -> Goal | None:
    """The race being prepared: the main goal if it is one, else the next race."""
    g = current(db, s, today)
    if g and g.is_race:
        return g
    today = today or date.today()
    ahead = [x for x in all_goals(db, s) if x.is_race and not x.archived and x.day and x.day >= today]
    return min(ahead, key=lambda x: x.date) if ahead else None


def _run_of(db: DB, g: Goal) -> dict | None:
    return next((a for a in db.activities(g.date, g.date)
                 if a.get("distance_km") and abs(a["distance_km"] * 1000 - g.distance_m) <= 0.06 * g.distance_m), None)


def result(db: DB, g: Goal) -> float | None:
    return g.result_s or (_run_of(db, g) or {}).get("duration_s")


def recent_race(db: DB, s: Settings | None = None, today: date | None = None, days: int = 21) -> dict | None:
    """The last race just run, with its time: the one typed in, else the run of that day of about that distance."""
    today = today or date.today()
    past = [g for g in all_goals(db, s) if g.is_race and g.day and today - timedelta(days=days) <= g.day < today]
    if not past:
        return None
    g = max(past, key=lambda x: x.date)
    run = _run_of(db, g)
    return {"goal": g, "time_s": g.result_s or (run or {}).get("duration_s"), "label_id": (run or {}).get("label_id"),
            "measured": g.result_s is None and run is not None}


def progress(db: DB, g: Goal, vma: float | None = None, today: date | None = None, weeks: int = 4) -> dict | None:
    """Where a goal without a finish line stands: mean of the last full weeks (or the current VMA) against the target."""
    if g.is_race:
        return None
    today = today or date.today()
    if g.kind == "vma":
        now = vma * 3.6 if vma else None
    else:
        end = today - timedelta(days=today.weekday() + 1)
        acts = db.activities((end - timedelta(days=7 * weeks - 1)).isoformat(), end.isoformat())
        now = (sum(a["distance_km"] or 0 for a in acts) if g.kind == "volume" else len(acts)) / weeks
    return {"now": now, "target": g.value, "unit": UNITS[g.kind], "ratio": now / g.value if now is not None and g.value else None}
